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
import csv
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

DEV_SEEDS, HOLDOUT_SEEDS = (11, 12, 13), (41, 42, 43)
BASE_PLANNERS = ('astar', 'hybrid_astar', 'smoothed_low_clearance', 'leadin_rescue_k3')
SOURCES = {  # registered: query count, planners, simulation seeds
    'results/raw/leadin_rescue_development_20261124':
        (20, BASE_PLANNERS + ('leadin_rescue_k6', 'leadin_straight'), DEV_SEEDS),
    'results/raw/margin_rescue_development_20261125':
        (24, BASE_PLANNERS + ('margin_rescue_08', 'margin_rescue_11'), DEV_SEEDS),
    'results/raw/leadin_holdout_20261125': (24, BASE_PLANNERS, HOLDOUT_SEEDS),
}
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
    '(class-balanced per-planner majority on the training maps, same weights as the tree). '
    'Selected iff tree balanced accuracy >= '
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
def tangent_yaws(points: np.ndarray, fallback: float) -> np.ndarray:
    chords = np.diff(points, axis=0)
    yaws = np.arctan2(chords[:, 1], chords[:, 0])
    return np.append(yaws, yaws[-1]) if len(yaws) else np.full(len(points), fallback)


def polyline(poses):
    """Stored path vertices without zero-length segments and their cumulative arc length."""
    points = [(poses[0].x, poses[0].y)]
    for pose in poses[1:]:
        if hypot(pose.x - points[-1][0], pose.y - points[-1][1]) > 1e-12:
            points.append((pose.x, pose.y))
    points = np.array(points, dtype=float)
    return points, np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(points, axis=0).T))])


def point_at(points: np.ndarray, along: np.ndarray, s: float) -> np.ndarray:
    return np.array([np.interp(s, along, points[:, 0]), np.interp(s, along, points[:, 1])])


def path_features(poses, grid, start: Pose2D, clearance: Clearance | None = None):
    """Vehicle-normalized geometry of one stored path; nothing is simulated.

    All distances are arc length along the stored polyline.  Samples come from
    ``resample``, whose i-th of n+1 samples lies exactly at arc i*length/n.
    Conventions: a stationary path (length 0) has no tangent, so its footprint uses
    the start yaw and curvature, heading mismatch and first corner are 0; the detour
    denominator is at least the 0.05 m sample spacing.
    """
    vehicle = baseline_vehicle()
    clearance = clearance or Clearance(grid)
    vertices, vertex_along = polyline(poses)
    length = float(vertex_along[-1])
    dense = resample(tuple(poses), VERIFY_SPACING_M)
    points = np.array([(p.x, p.y) for p in dense], dtype=float)
    yaws = tangent_yaws(points, start.yaw)
    along = np.linspace(0.0, length, len(points))
    footprint = np.array([clearance.footprint(Pose2D(x, y, yaw), vehicle)
                          for (x, y), yaw in zip(points, yaws)])
    point = np.array([clearance.point(Pose2D(x, y)) for x, y in points])
    start_window = along <= 2 * LOOKAHEAD_M

    curvature, first_corner, heading_mismatch = 0.0, length, 0.0
    if length > 1e-9:
        coarse = resample(tuple(poses), CURVATURE_SPACING_M)
        coarse_points = np.array([(p.x, p.y) for p in coarse], dtype=float)
        if len(coarse_points) >= 3:
            headings = np.arctan2(*np.diff(coarse_points, axis=0).T[::-1])
            turns = np.abs((np.diff(headings) + pi) % (2 * pi) - pi)
            spacing = length / (len(coarse_points) - 1)
            curvature = float(turns.max() / spacing)
            turn_along = np.linspace(0.0, length, len(coarse_points))[1:-1]
            for index in range(len(turns)):
                window = turns[(turn_along >= turn_along[index] - CORNER_WINDOW_M - 1e-9)
                               & (turn_along <= turn_along[index])]
                if window.sum() >= CORNER_TURN_RAD:
                    first_corner = float(turn_along[index])
                    break
        head = point_at(vertices, vertex_along, min(0.3, length)) - vertices[0]
        if hypot(*head) < 1e-9:  # path returns to its first point within 0.3 m
            head = vertices[1] - vertices[0]
        heading_mismatch = abs((atan2(head[1], head[0]) - start.yaw + pi) % (2 * pi) - pi)
    else:
        first_corner = 0.0
    straight = hypot(vertices[-1, 0] - start.x, vertices[-1, 1] - start.y)
    return {
        'min_clearance_w': float(footprint.min() / vehicle.width),
        'start_clearance_w': float(footprint[start_window].min() / vehicle.width),
        'curvature_ratio': curvature / CURVATURE_LIMIT,
        'start_offset_ld': hypot(vertices[0, 0] - start.x, vertices[0, 1] - start.y) / LOOKAHEAD_M,
        'heading_mismatch_rad': heading_mismatch,
        'first_corner_ld': first_corner / LOOKAHEAD_M,
        'bottleneck_w': float(2 * point.min() / vehicle.width),
        'detour': length / max(straight, VERIFY_SPACING_M) if length > 1e-9 else 1.0,
    }


# ---------------------------------------------------------------- units
def collect_units(sources=SOURCES):
    """One unit per query x planner with a stored path; every input file is hashed.

    ``sources`` maps a run folder to its registered (query count, planners,
    simulation seeds).  Manifests are checked against the registration first, then
    episodes and stored paths against the manifest; any mismatch aborts.  Pairs
    whose planning failed (no stored path) are only counted.
    The map is loaded once per batch; the yaml and the image the loader actually
    read are checked against the manifest hashes, and that grid is reused.
    """
    units, inputs, excluded = [], {}, Counter()
    for source, (expected_cases, registered_planners, registered_seeds) in sources.items():
        folder = ROOT / source
        episodes = previous.read_csv(folder / 'episodes.csv')
        inputs[f'{source}/episodes.csv'] = previous.digest(folder / 'episodes.csv')
        episode_rows = defaultdict(list)
        for row in episodes:
            episode_rows[row['case'], row['planner']].append(row)
        batches = sorted((folder / 'batches').iterdir())
        cases = {case for case, _ in episode_rows}
        if len(batches) != expected_cases or {b.name for b in batches} != cases:
            raise ValueError(f'{source}: batches and episode cases differ from the registered '
                             f'{expected_cases} queries')
        for batch in batches:
            manifest_path = batch / 'comparison_manifest.json'
            paths_path = batch / 'comparison_paths.csv'
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            prefix = f'{source}/batches/{batch.name}'
            inputs[f'{prefix}/comparison_manifest.json'] = previous.digest(manifest_path)
            inputs[f'{prefix}/comparison_paths.csv'] = previous.digest(paths_path)
            scenario = manifest['scenario']
            loaded = load_occupancy_map(scenario['map_path'])
            for key, path in (('map_yaml_sha256', loaded.yaml_path),
                              ('map_image_sha256', loaded.image_path)):
                actual = previous.digest(Path(path))
                if actual != manifest[key]:
                    raise ValueError(f'{prefix}: {key} does not match {path}')
                inputs[f'{prefix}/{key}'] = actual
            stored = defaultdict(list)
            for row in previous.read_csv(paths_path):
                stored[row['plan_id']].append(Pose2D(float(row['x_m']), float(row['y_m']),
                                                     float(row['yaw_rad'])))
            if (set(manifest['planners']) != set(registered_planners)
                    or [int(s) for s in manifest['simulation_seeds']] != list(registered_seeds)):
                raise ValueError(f'{prefix}: manifest planners or seeds differ from the registration')
            planners = sorted({planner for case, planner in episode_rows if case == batch.name})
            if set(planners) != set(registered_planners) or set(stored) - set(planners):
                raise ValueError(f'{prefix}: planners differ between manifest, episodes and paths')
            seeds = sorted(registered_seeds)
            for planner in planners:
                rows = episode_rows[batch.name, planner]
                if sorted(int(r['simulation_seed']) for r in rows) != seeds:
                    raise ValueError(f'{prefix}/{planner}: episodes do not cover seeds {seeds} once each')
                planned = {r['planning_status'] == 'success' for r in rows}
                if planned != {planner in stored}:
                    raise ValueError(f'{prefix}/{planner}: planning status disagrees with stored path')
                if planner not in stored:
                    excluded[planner] += 1
                    continue
                units.append({
                    'source': source, 'case': batch.name, 'map_id': manifest['map_image_sha256'],
                    'planner': planner, 'grid': loaded.grid,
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


def fit_tree(x, y, depth=MAX_DEPTH, min_leaf=MIN_LEAF, totals=None):
    """Class-balanced CART; returns a nested dict.

    Class weights are 1/n_reached and 1/n_failed of the root sample (``totals``).
    Leaves predict reached iff k_r * n_f >= k_f * n_r, compared in integers so a
    mathematical tie is not flipped by float summation.  Splits need a gain above
    1e-12; on equal gain the earlier feature and lower threshold are kept.
    """
    x, y = np.asarray(x, float), np.asarray(y, bool)
    if totals is None:
        totals = (max(1, int(y.sum())), max(1, int((~y).sum())))
    n_r, n_f = totals
    weights = np.where(y, 0.5 / n_r, 0.5 / n_f)
    k_r, k_f = int(y.sum()), int((~y).sum())
    leaf = {'leaf': k_r * n_f >= k_f * n_r, 'n': int(len(y))}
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
            'left': fit_tree(x[left], y[left], depth - 1, min_leaf, totals),
            'right': fit_tree(x[~left], y[~left], depth - 1, min_leaf, totals)}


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
    """Class-balanced per-planner majority, the same objective as the tree.

    With class weights 1/n_reached and 1/n_failed, a planner's units weigh more on
    the reached side iff its training reach rate >= the overall training reach rate
    (compared exactly as k_r * n_f >= k_f * n_r).  Ties and unseen planners predict
    reached, like a tree leaf; a training fold with one class predicts that class.
    """
    train_y = np.asarray(train_y, bool)
    n_r, n_f = int(train_y.sum()), int((~train_y).sum())
    if n_r == 0 or n_f == 0:
        return np.full(len(test_planners), n_r > 0, bool)
    counts = defaultdict(lambda: [0, 0])
    for planner, label in zip(train_planners, train_y):
        counts[planner][0 if label else 1] += 1
    return np.array([counts[p][0] * n_f >= counts[p][1] * n_r if p in counts else True
                     for p in test_planners], bool)


def planner_majority(train_planners, train_y, test_planners):
    """Auxiliary, descriptive only: unweighted per-planner majority (rate >= 0.5)."""
    overall = bool(np.mean(train_y) >= 0.5) if len(train_y) else True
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
    aux_pred = np.zeros(len(y), bool)
    for held in sorted(set(maps)):
        test = maps == held
        tree = fit_tree(x[~test], y[~test])
        tree_pred[test] = predict_tree(tree, x[test])
        base_pred[test] = planner_baseline(planners[~test], y[~test], planners[test])
        aux_pred[test] = planner_majority(planners[~test], y[~test], planners[test])
    return tree_pred, base_pred, aux_pred


def decide(y, tree_pred, base_pred):
    y = np.asarray(y, bool)
    counts = {'reached': int(y.sum()), 'not_reached': int((~y).sum())}
    tree_ba = balanced_accuracy(y, tree_pred)
    base_ba = balanced_accuracy(y, base_pred)
    if min(counts.values()) < MIN_CLASS_UNITS:
        verdict, unmet = 'undecidable', [f'class units >= {MIN_CLASS_UNITS}']
    else:
        unmet = []
        if not tree_ba >= MIN_BALANCED_ACCURACY - TOLERANCE:
            unmet.append(f'tree balanced accuracy >= {MIN_BALANCED_ACCURACY}')
        if not tree_ba - base_ba >= MIN_MARGIN_OVER_BASELINE - TOLERANCE:
            unmet.append(f'margin over baseline >= {MIN_MARGIN_OVER_BASELINE}')
        verdict = 'none' if unmet else 'selected'
    return {'rule': DECISION_RULE, 'units': len(y), 'class_counts': counts,
            'lomo_tree_balanced_accuracy': _finite(tree_ba),
            'lomo_baseline_balanced_accuracy': _finite(base_ba),
            'margin': _finite(tree_ba - base_ba), 'unmet_conditions': unmet,
            'verdict': verdict, 'follow_up': FOLLOW_UP[verdict]}


def _finite(value):
    return float(value) if np.isfinite(value) else None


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
    previous.write_json(output / 'run_start.json', {**state, 'sources': sources})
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
            'sources': sources, 'features': list(FEATURES), 'lookahead_m': LOOKAHEAD_M,
            'curvature_limit_per_m': CURVATURE_LIMIT, 'decision_rule': DECISION_RULE,
            'follow_up': FOLLOW_UP, 'units': len(units),
            'excluded_planning_failures': excluded, 'identical_paths': duplicates,
            'source_sha256': {previous.rel(p): previous.digest(p) for p in sources_hashed},
            'input_sha256': inputs,
        }
        previous.write_json(output / 'protocol_start.json', protocol)
        stage = 'features'
        clearances, rows = {}, []
        for unit in units:
            grid = unit['grid']
            if id(grid) not in clearances:
                clearances[id(grid)] = Clearance(grid)
            features = path_features(unit['poses'], grid, unit['start'], clearances[id(grid)])
            rows.append({'source': unit['source'], 'case': unit['case'], 'map_id': unit['map_id'],
                         'planner': unit['planner'], 'reached': unit['reached'], **features})
        stage = 'learn'
        x = np.array([[row[name] for name in FEATURES] for row in rows], float).reshape(-1, len(FEATURES))
        y = np.array([row['reached'] for row in rows], bool)
        planners = [row['planner'] for row in rows]
        maps = [row['map_id'] for row in rows]
        tree_pred, base_pred, aux_pred = leave_one_map_out(x, y, planners, maps)
        decision = decide(y, tree_pred, base_pred)
        final = fit_tree(x, y) if len(y) else None
        decision['final_tree'] = describe_tree(final) if final else None
        decision['maps'] = len(set(maps))
        decision['excluded_planning_failures'] = excluded
        decision['identical_paths'] = duplicates
        decision['auxiliary_unweighted_baseline_balanced_accuracy'] = _finite(
            balanced_accuracy(y, aux_pred))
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
        write_rows(output / 'features.csv', rows)
        previous.write_json(output / 'rule.json', {'features': list(FEATURES), 'tree': final,
                                                  'readable': decision['final_tree'],
                                                  'frozen': decision['verdict'] == 'selected'})
        previous.write_json(output / 'protocol.json', protocol | {'wall_time_s': perf_counter() - started})
        previous.write_json(output / 'decision.json', decision)
    except BaseException as exc:
        previous.write_json(output / 'aborted.json', {
            **state, 'stage': stage, 'error': f'{type(exc).__name__}: {exc}',
            'follow_up': FOLLOW_UP['aborted'], 'wall_time_s': perf_counter() - started})
        raise
    return decision


FEATURE_COLUMNS = ('source', 'case', 'map_id', 'planner', 'reached', *FEATURES,
                   'lomo_tree_predicts_reached', 'lomo_baseline_predicts_reached')


def write_rows(path: Path, rows):
    """features.csv with a fixed header, also when there are no units."""
    with path.open('x', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=FEATURE_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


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
