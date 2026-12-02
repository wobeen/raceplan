"""Develop a pre-drive geometric rule that predicts closed-loop reach (steering step 1).

Pre-registered in docs/FAILURE_RULE_DEVELOPMENT.md under research policy v2.  No
planner is re-run and nothing is driven: the inputs are the stored paths and
episode outcomes of three exposed runs.  Every unit is one query x planner with a
stored path; its label is "reached" (at least 2 of 3 seeds reached).  Features
are vehicle-normalized path geometry computed from the stored path and the map.
A class-balanced depth-2 decision tree is evaluated with leave-one-map-out and
compared with a planner-name baseline by ``decide``.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import importlib.util
import json
from math import atan2, hypot, pi, tan
from pathlib import Path
import platform
import sys
from time import perf_counter

import numpy as np

from raceplan.common import Pose2D, load_occupancy_map
from raceplan.defaults import baseline_tracker_config, baseline_vehicle
from raceplan.metrics import Clearance, resample

ROOT = Path(__file__).resolve().parents[1]


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


previous = _load('_leadin_dev_runner_for_rule', 'results/leadin_rescue_development.py')

SOURCES = ('results/raw/leadin_rescue_development_20261124',
           'results/raw/margin_rescue_development_20261125',
           'results/raw/leadin_holdout_20261125')
LOOKAHEAD_M = baseline_tracker_config().lookahead_distance
CURVATURE_LIMIT = tan(baseline_tracker_config().max_steering_angle) / baseline_vehicle().wheelbase
VERIFY_SPACING_M = 0.05
CURVATURE_SPACING_M = 0.1
CORNER_TURN_RAD = pi / 6
CORNER_WINDOW_M = 0.5
FEATURES = ('min_clearance_w', 'start_clearance_w', 'curvature_ratio', 'start_offset_ld',
            'heading_mismatch_rad', 'first_corner_ld', 'bottleneck_w', 'detour')
MAX_DEPTH = 2
MIN_LEAF = 5
MIN_CLASS_UNITS = 8
MIN_BALANCED_ACCURACY = 0.75
MIN_MARGIN_OVER_BASELINE = 0.10
TOLERANCE = 1e-9
COLLISION_START_S = 3.0
COLLISION_GOAL_M = 1.0
DECISION_RULE = (
    'unit = query x planner with a stored path; label reached iff >=2 of 3 seeds reached. '
    f'Undecidable if either class has fewer than {MIN_CLASS_UNITS} units. Leave-one-map-out '
    f'balanced accuracy of a class-balanced CART (depth <= {MAX_DEPTH}, min leaf {MIN_LEAF}) '
    f'on the {len(FEATURES)} pre-drive features is compared with a planner-name baseline '
    '(per-planner majority on the training maps). Selected iff tree balanced accuracy >= '
    f'{MIN_BALANCED_ACCURACY} and exceeds the baseline by >= {MIN_MARGIN_OVER_BASELINE} '
    f'(both with tolerance {TOLERANCE}); '
    'then the tree fitted on all units is frozen for the held-out step. Otherwise none.'
)
FOLLOW_UP = {
    'selected': 'freeze rule.json; step 2 held-out (seed >= 2108, inflated A* added) needs '
                'its own pre-registration, review and user approval',
    'none': 'record negative; per steering return to feature/GUI track unless the user decides otherwise',
    'undecidable': 'record; no rerun in this step',
    'aborted': 'record only; no rerun in this step',
}


# ---------------------------------------------------------------- features
def tangent_yaws(points: np.ndarray) -> np.ndarray:
    chords = np.diff(points, axis=0)
    yaws = np.arctan2(chords[:, 1], chords[:, 0])
    return np.append(yaws, yaws[-1]) if len(yaws) else np.zeros(len(points))


def arc_length(points: np.ndarray) -> np.ndarray:
    return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(points, axis=0).T))])


def path_features(poses, grid, start: Pose2D, clearance: Clearance | None = None):
    """Vehicle-normalized geometry of one stored path; nothing is simulated."""
    vehicle = baseline_vehicle()
    clearance = clearance or Clearance(grid)
    dense = resample(tuple(poses), VERIFY_SPACING_M)
    points = np.array([(p.x, p.y) for p in dense], dtype=float)
    yaws = tangent_yaws(points)
    along = arc_length(points)
    footprint = np.array([clearance.footprint(Pose2D(x, y, yaw), vehicle)
                          for (x, y), yaw in zip(points, yaws)])
    point = np.array([clearance.point(Pose2D(x, y)) for x, y in points])
    start_window = along <= 2 * LOOKAHEAD_M

    coarse = resample(tuple(poses), CURVATURE_SPACING_M)
    coarse_points = np.array([(p.x, p.y) for p in coarse], dtype=float)
    if len(coarse_points) >= 3:
        headings = np.arctan2(*np.diff(coarse_points, axis=0).T[::-1])
        turns = np.abs((np.diff(headings) + pi) % (2 * pi) - pi)
        spacing = arc_length(coarse_points)[-1] / (len(coarse_points) - 1)
        curvature = float(turns.max() / spacing) if spacing > 0 else 0.0
        turn_along = arc_length(coarse_points)[1:-1]
        first_corner = float(arc_length(coarse_points)[-1])
        for index in range(len(turns)):
            window = turns[(turn_along >= turn_along[index] - CORNER_WINDOW_M)
                           & (turn_along <= turn_along[index])]
            if window.sum() >= CORNER_TURN_RAD:
                first_corner = float(turn_along[index])
                break
    else:
        curvature, first_corner = 0.0, float(along[-1])

    head = points[min(len(points) - 1, int(round(0.3 / VERIFY_SPACING_M)))] - points[0]
    initial_heading = atan2(head[1], head[0]) if np.any(head) else start.yaw
    straight = hypot(points[-1, 0] - start.x, points[-1, 1] - start.y)
    return {
        'min_clearance_w': float(footprint.min() / vehicle.width),
        'start_clearance_w': float(footprint[start_window].min() / vehicle.width),
        'curvature_ratio': curvature / CURVATURE_LIMIT,
        'start_offset_ld': hypot(points[0, 0] - start.x, points[0, 1] - start.y) / LOOKAHEAD_M,
        'heading_mismatch_rad': abs((initial_heading - start.yaw + pi) % (2 * pi) - pi),
        'first_corner_ld': first_corner / LOOKAHEAD_M,
        'bottleneck_w': float(2 * point.min() / vehicle.width),
        'detour': float(along[-1] / straight) if straight > 1e-9 else 1.0,
    }


# ---------------------------------------------------------------- units
def collect_units(sources=SOURCES):
    """One unit per query x planner with a stored path; every input file is hashed.

    Map files are checked against the manifest hashes.  (query, planner) pairs with
    episodes but no stored path are planning failures and are only counted.
    """
    units, inputs, excluded = [], {}, Counter()
    for source in sources:
        folder = ROOT / source
        episodes = previous.read_csv(folder / 'episodes.csv')
        inputs[f'{source}/episodes.csv'] = previous.digest(folder / 'episodes.csv')
        episode_rows = defaultdict(list)
        for row in episodes:
            episode_rows[row['case'], row['planner']].append(row)
        for batch in sorted((folder / 'batches').iterdir()):
            manifest_path = batch / 'comparison_manifest.json'
            paths_path = batch / 'comparison_paths.csv'
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            prefix = f'{source}/batches/{batch.name}'
            inputs[f'{prefix}/comparison_manifest.json'] = previous.digest(manifest_path)
            inputs[f'{prefix}/comparison_paths.csv'] = previous.digest(paths_path)
            scenario = manifest['scenario']
            for key, path in (('map_yaml_sha256', scenario['map_path']),
                              ('map_image_sha256', manifest['map_image'])):
                actual = previous.digest(Path(path))
                if actual != manifest[key]:
                    raise ValueError(f'{prefix}: {key} does not match {path}')
                inputs[f'{prefix}/{key}'] = actual
            stored = defaultdict(list)
            for row in previous.read_csv(paths_path):
                stored[row['plan_id']].append(Pose2D(float(row['x_m']), float(row['y_m']),
                                                     float(row['yaw_rad'])))
            planners = sorted({planner for case, planner in episode_rows if case == batch.name})
            if set(stored) - set(planners):
                raise ValueError(f'{prefix}: stored paths without episodes')
            for planner in planners:
                rows = episode_rows[batch.name, planner]
                if len(rows) != 3:
                    raise ValueError(f'{prefix}/{planner}: expected 3 episodes, got {len(rows)}')
                if planner not in stored:
                    excluded[planner] += 1
                    continue
                units.append({
                    'source': source, 'case': batch.name, 'map_id': manifest['map_image_sha256'],
                    'planner': planner, 'map_yaml': scenario['map_path'],
                    'start': Pose2D(**scenario['start']), 'poses': stored[planner], 'episodes': rows,
                    'reached': sum(r['failure_class'] == 'reached' for r in rows) >= 2})
    return units, inputs, dict(excluded)


def identical_path_groups(units):
    """Descriptive: same-query units whose stored paths coincide, and label disagreements."""
    groups = defaultdict(list)
    for unit in units:
        groups[unit['source'], unit['case'], tuple((p.x, p.y) for p in unit['poses'])].append(unit)
    shared = [g for g in groups.values() if len(g) > 1]
    return {'distinct_paths': len(groups), 'shared_groups': len(shared),
            'label_disagreements': [f"{g[0]['source']}/{g[0]['case']}:"
                                    + ';'.join(u['planner'] for u in g)
                                    for g in shared if len({u['reached'] for u in g}) > 1]}


# ---------------------------------------------------------------- learning
def balanced_accuracy(truth, predicted) -> float:
    truth, predicted = np.asarray(truth, bool), np.asarray(predicted, bool)
    rates = [float((predicted[truth == value] == value).mean())
             for value in (True, False) if (truth == value).any()]
    return float(np.mean(rates)) if rates else float('nan')


def _weighted_gini(labels, weights):
    total = weights.sum()
    if total <= 0:
        return 0.0
    share = weights[labels].sum() / total
    return 1.0 - share ** 2 - (1.0 - share) ** 2


def fit_tree(x, y, depth=MAX_DEPTH, min_leaf=MIN_LEAF, weights=None):
    """Class-balanced CART; returns a nested dict.  Leaves predict the weighted majority."""
    x, y = np.asarray(x, float), np.asarray(y, bool)
    if weights is None:
        counts = {value: max(1, int((y == value).sum())) for value in (True, False)}
        weights = np.where(y, 0.5 / counts[True], 0.5 / counts[False])
    leaf = {'leaf': bool(weights[y].sum() >= weights[~y].sum()), 'n': int(len(y))}
    if depth == 0 or len(y) < 2 * min_leaf or y.all() or not y.any():
        return leaf
    parent = _weighted_gini(y, weights) * weights.sum()
    best = None
    for feature in range(x.shape[1]):
        values = np.unique(x[:, feature])
        for threshold in (values[:-1] + values[1:]) / 2:
            left = x[:, feature] <= threshold
            if left.sum() < min_leaf or (~left).sum() < min_leaf:
                continue
            impurity = (_weighted_gini(y[left], weights[left]) * weights[left].sum()
                        + _weighted_gini(y[~left], weights[~left]) * weights[~left].sum())
            gain = parent - impurity
            if best is None or gain > best[0] + 1e-12:
                best = (gain, feature, float(threshold), left)
    if best is None or best[0] <= 1e-12:
        return leaf
    _, feature, threshold, left = best
    return {'feature': feature, 'threshold': threshold, 'n': int(len(y)),
            'left': fit_tree(x[left], y[left], depth - 1, min_leaf, weights[left]),
            'right': fit_tree(x[~left], y[~left], depth - 1, min_leaf, weights[~left])}


def predict_tree(tree, x):
    x = np.atleast_2d(np.asarray(x, float))
    out = []
    for row in x:
        node = tree
        while 'leaf' not in node:
            node = node['left'] if row[node['feature']] <= node['threshold'] else node['right']
        out.append(node['leaf'])
    return np.array(out, bool)


def describe_tree(tree, names=FEATURES):
    if 'leaf' in tree:
        return {'predict_reached': tree['leaf'], 'n': tree['n']}
    return {'if': f"{names[tree['feature']]} <= {tree['threshold']:.6g}", 'n': tree['n'],
            'then': describe_tree(tree['left'], names), 'else': describe_tree(tree['right'], names)}


def planner_baseline(train_planners, train_y, test_planners):
    """Per-planner majority on training maps; unseen planners get the overall majority."""
    overall = bool(np.mean(train_y) >= 0.5)
    rate = defaultdict(list)
    for planner, label in zip(train_planners, train_y):
        rate[planner].append(label)
    return np.array([bool(np.mean(rate[p]) >= 0.5) if p in rate else overall
                     for p in test_planners], bool)


def leave_one_map_out(x, y, planners, maps):
    x, y = np.asarray(x, float), np.asarray(y, bool)
    planners, maps = np.asarray(planners), np.asarray(maps)
    tree_pred = np.zeros(len(y), bool)
    base_pred = np.zeros(len(y), bool)
    for held in sorted(set(maps)):
        test = maps == held
        tree = fit_tree(x[~test], y[~test])
        tree_pred[test] = predict_tree(tree, x[test])
        base_pred[test] = planner_baseline(planners[~test], y[~test], planners[test])
    return tree_pred, base_pred


def decide(y, tree_pred, base_pred):
    y = np.asarray(y, bool)
    counts = {'reached': int(y.sum()), 'not_reached': int((~y).sum())}
    tree_ba = balanced_accuracy(y, tree_pred)
    base_ba = balanced_accuracy(y, base_pred)
    if min(counts.values()) < MIN_CLASS_UNITS:
        verdict = 'undecidable'
    elif (tree_ba >= MIN_BALANCED_ACCURACY - TOLERANCE
          and tree_ba - base_ba >= MIN_MARGIN_OVER_BASELINE - TOLERANCE):
        verdict = 'selected'
    else:
        verdict = 'none'
    return {'rule': DECISION_RULE, 'units': len(y), 'class_counts': counts,
            'lomo_tree_balanced_accuracy': tree_ba, 'lomo_baseline_balanced_accuracy': base_ba,
            'margin': tree_ba - base_ba, 'verdict': verdict, 'follow_up': FOLLOW_UP[verdict]}


def per_planner_accuracy(y, tree_pred, base_pred, planners):
    """Descriptive only: LOMO balanced accuracy inside each planner (no refit)."""
    y, planners = np.asarray(y, bool), np.asarray(planners)
    out = {}
    for planner in sorted(set(planners)):
        mask = planners == planner
        both = y[mask].any() and not y[mask].all()
        out[planner] = {
            'units': int(mask.sum()), 'reached': int(y[mask].sum()),
            'tree_balanced_accuracy': balanced_accuracy(y[mask], tree_pred[mask]) if both else None,
            'baseline_balanced_accuracy': balanced_accuracy(y[mask], base_pred[mask]) if both else None}
    return out


def collision_phase(row) -> str:
    """Descriptive: where a driving collision happened."""
    if row['failure_class'] != 'driving_collision':
        return ''
    if float(row['completion_time_s']) <= COLLISION_START_S:
        return 'start'
    if float(row['goal_distance_m']) <= COLLISION_GOAL_M:
        return 'goal_approach'
    return 'middle'


# ---------------------------------------------------------------- run
def run(output: Path, prereg_commit: str, sources=SOURCES):
    if output.exists():
        raise ValueError('output directory already exists')
    state = previous.repository_state(prereg_commit)
    output.mkdir(parents=True)
    started = perf_counter()
    stage = 'collect'
    try:
        units, inputs, excluded = collect_units(sources)
        duplicates = identical_path_groups(units)
        sources_hashed = sorted((ROOT / 'src/raceplan').rglob('*.py')) + [Path(__file__).resolve(),
                                                                         ROOT / 'results/leadin_rescue_development.py']
        protocol = {
            'kind': 'development_rule_on_exposed_results_no_driving',
            'policy': 'research policy v2; steering 2026-12-02 step 1', **state,
            'uv_lock_sha256': previous.digest(ROOT / 'uv.lock'),
            'python': sys.version.split()[0], 'platform': platform.platform(),
            'sources': list(sources), 'features': list(FEATURES), 'lookahead_m': LOOKAHEAD_M,
            'curvature_limit_per_m': CURVATURE_LIMIT, 'decision_rule': DECISION_RULE,
            'follow_up': FOLLOW_UP, 'units': len(units),
            'excluded_planning_failures': excluded, 'identical_paths': duplicates,
            'source_sha256': {previous.rel(p): previous.digest(p) for p in sources_hashed},
            'input_sha256': inputs,
        }
        previous.write_json(output / 'protocol_start.json', protocol)
        stage = 'features'
        grids, clearances, rows = {}, {}, []
        for unit in units:
            if unit['map_yaml'] not in grids:
                grids[unit['map_yaml']] = load_occupancy_map(unit['map_yaml']).grid
                clearances[unit['map_yaml']] = Clearance(grids[unit['map_yaml']])
            features = path_features(unit['poses'], grids[unit['map_yaml']], unit['start'],
                                     clearances[unit['map_yaml']])
            rows.append({'source': unit['source'], 'case': unit['case'], 'map_id': unit['map_id'],
                         'planner': unit['planner'], 'reached': unit['reached'], **features})
        stage = 'learn'
        x = np.array([[row[name] for name in FEATURES] for row in rows], float)
        y = np.array([row['reached'] for row in rows], bool)
        planners = [row['planner'] for row in rows]
        maps = [row['map_id'] for row in rows]
        tree_pred, base_pred = leave_one_map_out(x, y, planners, maps)
        decision = decide(y, tree_pred, base_pred)
        final = fit_tree(x, y)
        decision['final_tree'] = describe_tree(final)
        decision['maps'] = len(set(maps))
        decision['excluded_planning_failures'] = excluded
        decision['identical_paths'] = duplicates
        decision['per_planner'] = per_planner_accuracy(y, tree_pred, base_pred, planners)
        for row, tp, bp in zip(rows, tree_pred, base_pred):
            row['lomo_tree_predicts_reached'] = bool(tp)
            row['lomo_baseline_predicts_reached'] = bool(bp)
        phases = Counter()
        for unit in units:
            for episode in unit['episodes']:
                phase = collision_phase(episode)
                if phase:
                    phases[unit['planner'], phase] += 1
        decision['collision_phase_counts'] = {f'{p}/{ph}': n for (p, ph), n in sorted(phases.items())}
        previous.write_csv(output / 'features.csv', rows)
        previous.write_json(output / 'rule.json', {'features': list(FEATURES),
                                                  'tree': final, 'readable': describe_tree(final),
                                                  'frozen': decision['verdict'] == 'selected'})
        previous.write_json(output / 'protocol.json', protocol | {'wall_time_s': perf_counter() - started})
        previous.write_json(output / 'decision.json', decision)
    except BaseException as exc:
        previous.write_json(output / 'aborted.json', {
            'stage': stage, 'error': f'{type(exc).__name__}: {exc}',
            'follow_up': FOLLOW_UP['aborted'], 'wall_time_s': perf_counter() - started})
        raise
    return decision


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--prereg-commit', required=True)
    args = parser.parse_args(argv)
    decision = run(args.output_dir.resolve(), args.prereg_commit)
    print(json.dumps({k: v for k, v in decision.items() if k != 'rule'}, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
