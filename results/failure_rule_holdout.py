"""Held-out test of the frozen failure rule (steering step 2).

Pre-registered in docs/FAILURE_RULE_HOLDOUT.md under research policy v2.  Two phases:

``predict``  generate novel maps from seed 2108 on, plan every query with four planners
             (A*, inflated A*, Hybrid A*, smoothed A*), compute the step-1 features and the
             frozen rule's prediction for every stored path, and write the paths and
             predictions.  Nothing is driven.  The outputs are committed before driving.
``drive``    verify the committed predictions, drive exactly the frozen paths (A* is
             re-planned and must match; the other planners are replayed), label each
             query x planner (reached iff >= 2 of 3 seeds), and apply ``decide``.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import heapq
import importlib.util
import json
import os
from pathlib import Path
import platform
import sys
from time import perf_counter

import numpy as np
from PIL import Image
import yaml

from raceplan.common import OccupancyGrid, Pose2D, load_occupancy_map, load_scenario
from raceplan.defaults import baseline_hybrid_astar, baseline_vehicle
from raceplan.metrics import Clearance
from raceplan.planners import AStarPlanner
from raceplan.planners.custom import load_custom_planner
from raceplan.planners.execution import plan_once

ROOT = Path(__file__).resolve().parents[1]


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rule_dev = _load('_failure_rule_dev_for_holdout', 'results/failure_rule_development.py')
holdout = _load('_leadin_holdout_for_rule', 'results/leadin_holdout.py')
development = holdout.development
previous = holdout.previous
identity = holdout.identity

STEP1 = ROOT / 'results/analysis/failure_rule_development_20261202'
RULE_SHA256 = '371bc17f7b8427a11ad51d82ebe0fef823a4e590edc8b3e7e5036634fdfecc6d'
DEV_FEATURES_SHA256 = '9fabab8f7993798355dc5cf49a74f741d819924fcb506dc120085d49e8346234'
INFLATED_PLUGIN = ROOT / 'results/inflated_astar_planner.py'
REPLAY_PLUGIN = ROOT / 'results/replay_planner.py'
BASE_PLUGIN = development.BASE_PLUGIN
POOL_SEEDS = tuple(range(2108, 3000))       # scanned in order until every family quota is full
EARLIER_HOLDOUT_SEEDS = tuple(range(2000, 2108))   # scanned by the lead-in held-out
PER_FAMILY = 8
SMOKE_SEEDS = (1995, 1996)                  # this runner's tests only
SIMULATION_SEEDS = (51, 52, 53)
NOISE = development.NOISE
TIMEOUT = development.TIMEOUT
ASTAR, INFLATED, HYBRID, SMOOTHED = 'astar', 'astar_inflated', 'hybrid_astar', 'smoothed_low_clearance'
PLANNERS = (ASTAR, INFLATED, HYBRID, SMOOTHED)
REPLAY = [(REPLAY_PLUGIN, 'ReplayInflatedAStar'), (REPLAY_PLUGIN, 'ReplayHybridAStar'),
          (REPLAY_PLUGIN, 'ReplaySmoothed')]
SEEN = (HYBRID, SMOOTHED)                     # planners present in step 1
MIN_BALANCED_ACCURACY = 0.70
MIN_BOOTSTRAP_LOWER = 0.50
MIN_MARGIN_OVER_BASELINE = 0.10
MIN_CLASS_UNITS = 8
MIN_UNSEEN_PREDICTED = 8
MIN_UNSEEN_PRECISION = 0.80
TOLERANCE = 1e-9
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 20261202
BAND = (1.25, 1.50)
DECISION_RULE = (
    'Primary set: query x planner units with a stored path that is not identical (x, y) to the '
    'raw A* path of the same query (A* itself and post-processor fallbacks are reported only). '
    'Label reached iff >= 2 of 3 seeds reached. (a) Seen planners (hybrid_astar, '
    'smoothed_low_clearance): undecidable if either class has fewer than '
    f'{MIN_CLASS_UNITS} seen primary units; supported iff on seen primary units the frozen rule '
    f'balanced accuracy >= {MIN_BALANCED_ACCURACY} (tolerance {TOLERANCE}), the 2.5th percentile of '
    f'{BOOTSTRAP_RESAMPLES} map-cluster bootstrap resamples (seed {BOOTSTRAP_SEED}) of that balanced '
    f'accuracy > {MIN_BOOTSTRAP_LOWER} (strict, no tolerance), and the rule '
    f'balanced accuracy exceeds the frozen planner-name baseline by >= {MIN_MARGIN_OVER_BASELINE} '
    f'(tolerance {TOLERANCE}); otherwise not_supported. (b) Unseen planner astar_inflated: '
    f'untested if fewer than {MIN_UNSEEN_PREDICTED} of its primary units are predicted reached; '
    f'confirmed iff the precision of those predictions >= {MIN_UNSEEN_PRECISION} (tolerance '
    f'{TOLERANCE}); otherwise refuted.'
)
FOLLOW_UP = {
    'supported': 'rule supported on held-out maps for seen planners; next step (planner-side '
                 'gate or write-up) needs a new steering check and user approval',
    'not_supported': 'record negative; per steering return to feature/GUI track unless the user '
                     'decides otherwise',
    'undecidable': 'record; no rerun with these seeds',
    'aborted': 'record only; no rerun with these seeds',
}
INTERPRETATION = {
    ('supported', 'confirmed'): 'the rule beats planner identity on seen planners and its reach '
                                'predictions also hold for an unseen planner',
    ('supported', 'refuted'): 'supported for seen planners only; for the unseen planner path '
                              'clearance above the threshold does not imply reach',
    ('supported', 'untested'): 'supported for seen planners; unseen-planner generalisation untested',
    'not_supported': 'the frozen rule does not beat planner identity (which already encodes each '
                     "planner's validation gate and fallback) by 0.10 on seen planners, or its "
                     'seen-planner held-out balanced accuracy or bootstrap bound is too low; '
                     'part (b) is descriptive only',
    'undecidable': 'too few seen primary units of one class; part (b) is descriptive only',
}
PREDICTION_FILES = ('predictions.csv', 'queries.csv', 'novelty.json', 'protocol_predict.json',
                    'run_start.json')
COMMITTED = ROOT / 'results/analysis/failure_rule_holdout_20261202/predict'


# ---------------------------------------------------------------- frozen inputs
def frozen_rule():
    path = STEP1 / 'rule.json'
    if previous.digest(path) != RULE_SHA256:
        raise ValueError('rule.json differs from the frozen step-1 rule')
    rule = json.loads(path.read_text(encoding='utf-8'))
    if tuple(rule['features']) != rule_dev.FEATURES or not rule['frozen']:
        raise ValueError('rule.json is not the frozen step-1 rule')
    return rule['tree']


def frozen_baseline():
    """Class-balanced planner-name baseline fitted on all step-1 units, then frozen."""
    path = STEP1 / 'features.csv'
    if previous.digest(path) != DEV_FEATURES_SHA256:
        raise ValueError('step-1 features.csv differs from the frozen file')
    rows = previous.read_csv(path)
    planners = [r['planner'] for r in rows]
    labels = [r['reached'] == 'True' for r in rows]
    return {p: bool(rule_dev.planner_baseline(planners, labels, [p])[0]) for p in PLANNERS}


# ---------------------------------------------------------------- maps and queries
def inventory():
    """Committed inventory, every generated development/smoke map, and every seed the lead-in
    held-out scanned (2000-2107), so new maps are novel against all of them."""
    grids, queries = holdout.inventory_with_development()
    for seed in EARLIER_HOLDOUT_SEEDS + SMOKE_SEEDS:
        family, grid, pairs, _ = holdout.generate(seed)
        grids[f'generated seed {seed}'] = grid
        queries |= {identity.query_fingerprint_v2(grid, *pair) for pair in pairs if pair is not None}
    return grids, queries


def write_inputs(folder: Path, pool):
    """Every available query of every kept map, in seed order (no stratification)."""
    scenarios, unavailable = [], []
    for seed, (family, grid, pairs, rectangles) in sorted(pool.items()):
        member = folder / f'seed{seed}_{family}'
        member.mkdir(parents=True)
        image = np.flipud(np.where(grid.occupied, 0, 255)).astype('uint8')
        Image.fromarray(image).save(member / 'map.pgm')
        (member / 'map.yaml').write_text(yaml.safe_dump({
            'image': 'map.pgm', 'resolution': development.RESOLUTION,
            'origin': [0.0, 0.0, 0.0], 'license': 'CC0-1.0',
            'source': f'RacePlan failure-rule held-out generator seed {seed}'}), encoding='utf-8')
        previous.write_json(member / 'geometry.json', {'rectangles_m': rectangles})
        for index, pair in enumerate(pairs):
            if pair is None:
                unavailable.append(f'{seed}/q{index}')
                continue
            start, goal = pair
            scenario = member / f'q{index}.yaml'
            scenario.write_text(yaml.safe_dump({
                'name': f'seed{seed}_{family}_q{index}', 'map': 'map.yaml',
                'start': [start.x, start.y, start.yaw], 'goal': [goal.x, goal.y, goal.yaw],
                'map_seed': seed, 'simulation_seed': SIMULATION_SEEDS[0], 'timeout_s': TIMEOUT}),
                encoding='utf-8')
            identity.validate_scenario_roundtrip(grid, start, goal, scenario)
            scenarios.append(scenario)
    return scenarios, unavailable


def case_name(scenario: Path) -> str:
    return f'{scenario.parent.name}__{scenario.stem}'


def query_maximin_w(grid, start: Pose2D, goal: Pose2D) -> float:
    """Descriptive, planner-free: 2 x (max over 8-connected free-cell routes from the start
    cell to the goal cell of the min cell-centre clearance) / W.  0 if no route exists."""
    clearance = Clearance(grid)
    rows, columns = np.indices(grid.occupied.shape)
    x = grid.origin_x + (columns + 0.5) * grid.resolution
    y = grid.origin_y + (rows + 0.5) * grid.resolution
    boundary = np.minimum.reduce([x - grid.origin_x, clearance.right - x,
                                  y - grid.origin_y, clearance.top - y])
    value = boundary.copy()
    for x0, y0, x1, y1 in clearance.bounds:
        dx = np.maximum.reduce([x0 - x, np.zeros_like(x), x - x1])
        dy = np.maximum.reduce([y0 - y, np.zeros_like(y), y - y1])
        value = np.minimum(value, np.hypot(dx, dy))
    value[grid.occupied] = -1.0
    source, target = grid.world_to_grid(start.x, start.y), grid.world_to_grid(goal.x, goal.y)
    if not (grid.is_free(source) and grid.is_free(target)):
        return 0.0
    best = np.full(grid.occupied.shape, -np.inf)
    best[source] = value[source]
    heap = [(-best[source], source)]
    while heap:
        width, cell = heapq.heappop(heap)
        width = -width
        if cell == target:
            return float(2 * width / baseline_vehicle().width)
        if width < best[cell]:
            continue
        for d_row in (-1, 0, 1):
            for d_column in (-1, 0, 1):
                other = (cell[0] + d_row, cell[1] + d_column)
                if other == cell or not grid.is_free(other):
                    continue
                candidate = min(width, value[other])
                if candidate > best[other]:
                    best[other] = candidate
                    heapq.heappush(heap, (-candidate, other))
    return 0.0


# ---------------------------------------------------------------- planning and prediction
def planners():
    return {ASTAR: AStarPlanner(), INFLATED: load_custom_planner(f'{INFLATED_PLUGIN}:InflatedAStar')[0],
            HYBRID: baseline_hybrid_astar(),
            SMOOTHED: load_custom_planner(f'{BASE_PLUGIN}:SmoothedLowClearance')[0]}


def plan_case(scenario: Path):
    """One plan per planner on the physical map, recorded for replay.

    Fresh planner instances per query and ``plan_once`` exactly as ``experiment`` calls it:
    a custom planner's exception or contract violation becomes a planning_error record.
    """
    loaded = load_scenario(scenario)
    grid = load_occupancy_map(loaded.map_path).grid
    plans = {}
    for name, planner in planners().items():
        planning_grid = OccupancyGrid(grid.occupied, grid.resolution, grid.origin_x, grid.origin_y)
        result = plan_once(planner, planning_grid, loaded.start, loaded.goal,
                           timeout_s=loaded.timeout_s, is_custom=name in (INFLATED, SMOOTHED)).result
        plans[name] = {
            'status': result.status.value,
            'poses': [[p.x, p.y, p.yaw] for p in result.path.poses] if result.path else [],
            'cost': result.path.cost if result.path else 0.0,
            'expanded_nodes': result.expanded_nodes, 'planning_time_s': result.planning_time_s,
            'metadata': json.loads(json.dumps(dict(result.metadata), default=str))}
    return {'start': [loaded.start.x, loaded.start.y, loaded.start.yaw],
            'goal': [loaded.goal.x, loaded.goal.y, loaded.goal.yaw], 'plans': plans}, loaded, grid


def same_xy(first, second) -> bool:
    return len(first) == len(second) and all(a[0] == b[0] and a[1] == b[1]
                                             for a, b in zip(first, second))


def case_rows(scenario: Path, record, loaded, grid, tree, baseline):
    """Prediction rows and the query row for one case (shared by predict and drive)."""
    case = case_name(scenario)
    map_id = previous.digest(Path(loaded.map_path).with_suffix('.pgm'))
    rows = prediction_rows(case, record, loaded, grid, map_id, tree, baseline)
    return rows, {'case': case, 'map_id': map_id, 'family': scenario.parent.name.split('_', 1)[1],
                  'query_maximin_w': rows[0]['query_maximin_w']}


def recompute_predictions(output: Path):
    """Re-derive every prediction from the committed paths and inputs (no planning)."""
    tree, baseline = frozen_rule(), frozen_baseline()
    expected = []
    for query in previous.read_csv(output / 'queries.csv'):
        seed_folder, name = query['case'].split('__')
        scenario = output / 'inputs' / seed_folder / f'{name}.yaml'
        record = json.loads((output / 'paths' / f"{query['case']}.json").read_text(encoding='utf-8'))
        loaded = load_scenario(scenario)
        rows, _ = case_rows(scenario, record, loaded, load_occupancy_map(loaded.map_path).grid,
                            tree, baseline)
        expected += [{k: str(v) for k, v in row.items()} for row in rows]
    if expected != previous.read_csv(output / 'predictions.csv'):
        raise ValueError('predictions.csv does not match the frozen rule on the committed paths')


def prediction_rows(case: str, record, loaded, grid, map_id: str, tree, baseline):
    clearance = Clearance(grid)
    astar = record['plans'][ASTAR]['poses']
    maximin = query_maximin_w(grid, loaded.start, loaded.goal)
    rows = []
    for name in PLANNERS:
        plan = record['plans'][name]
        row = {'case': case, 'map_id': map_id, 'planner': name, 'planning_status': plan['status'],
               'same_as_astar': '', 'primary': False, 'query_maximin_w': maximin,
               **{f: '' for f in rule_dev.FEATURES},
               'rule_predicts_reached': '', 'baseline_predicts_reached': ''}
        if plan['status'] == 'success':
            poses = [Pose2D(*pose) for pose in plan['poses']]
            features = rule_dev.path_features(poses, grid, loaded.start, clearance)
            same = same_xy(plan['poses'], astar) if astar else False
            row |= {**features, 'same_as_astar': same, 'primary': not same,
                    'rule_predicts_reached': bool(rule_dev.predict_tree(
                        tree, [[features[f] for f in rule_dev.FEATURES]])[0]),
                    'baseline_predicts_reached': baseline[name]}
        rows.append(row)
    return rows


def predict(output: Path, prereg_commit: str, pool_seeds=POOL_SEEDS, per_family=PER_FAMILY):
    if output.exists():
        raise ValueError('output directory already exists')
    if COMMITTED.exists():
        raise ValueError('predictions were already committed; the predict phase runs once')
    if set(pool_seeds) & set(holdout.DEVELOPMENT_GENERATED + EARLIER_HOLDOUT_SEEDS):
        raise ValueError('pool overlaps exposed seeds')
    state = previous.repository_state(prereg_commit)
    tree, baseline = frozen_rule(), frozen_baseline()
    output.mkdir(parents=True)
    started = perf_counter()
    previous.write_json(output / 'run_start.json', {**state, 'phase': 'predict'})
    stage = 'pool'
    try:
        pool, report, skipped, last = holdout.build_pool(pool_seeds, inventory(), per_family)
        previous.write_json(output / 'novelty.json', {
            'members': report, 'skipped_near_or_exact_duplicates': skipped,
            'near_duplicate_iou': development.NEAR_DUPLICATE_IOU, 'per_family': per_family,
            'scanned_seeds': [min(pool_seeds), last]})
        scenarios, unavailable = write_inputs(output / 'inputs', pool)
        stage = 'plan'
        rows, queries = [], []
        (output / 'paths').mkdir()
        for scenario in scenarios:
            record, loaded, grid = plan_case(scenario)
            previous.write_json(output / 'paths' / f'{case_name(scenario)}.json', record)
            local, query = case_rows(scenario, record, loaded, grid, tree, baseline)
            rows += local
            queries.append(query)
        previous.write_csv(output / 'predictions.csv', rows)
        previous.write_csv(output / 'queries.csv', queries)
        protocol = {
            'kind': 'held_out_prediction_phase', 'policy': 'research policy v2; steering step 2',
            **state, 'uv_lock_sha256': previous.digest(ROOT / 'uv.lock'),
            'python': sys.version.split()[0], 'platform': platform.platform(),
            'scanned_seeds_consumed': [min(pool_seeds), last], 'pool_kept': sorted(pool),
            'unavailable_queries': unavailable, 'queries': len(scenarios),
            'planners': list(PLANNERS), 'timeout_s': TIMEOUT,
            'rule_sha256': RULE_SHA256, 'dev_features_sha256': DEV_FEATURES_SHA256,
            'frozen_baseline': baseline, 'decision_rule': DECISION_RULE,
            'source_sha256': {previous.rel(p): previous.digest(p) for p in source_files()},
            'input_sha256': {p.relative_to(output).as_posix(): previous.digest(p)
                             for p in sorted((output / 'inputs').rglob('*')) if p.is_file()},
            'paths_sha256': {p.name: previous.digest(p) for p in sorted((output / 'paths').iterdir())},
            'wall_time_s': perf_counter() - started,
        }
        previous.write_json(output / 'protocol_predict.json', protocol)
    except BaseException as exc:
        previous.write_json(output / 'aborted.json', {
            **state, 'phase': 'predict', 'stage': stage, 'error': f'{type(exc).__name__}: {exc}',
            'follow_up': FOLLOW_UP['aborted'], 'wall_time_s': perf_counter() - started})
        raise
    return rows


def source_files():
    return sorted((ROOT / 'src/raceplan').rglob('*.py')) + [
        Path(__file__).resolve(), INFLATED_PLUGIN, REPLAY_PLUGIN, BASE_PLUGIN,
        ROOT / 'results/failure_rule_development.py', ROOT / 'results/leadin_holdout.py',
        ROOT / 'results/margin_rescue_development.py', ROOT / 'results/leadin_rescue_development.py',
        ROOT / 'results/turn_aware_query_identity_v2.py']


# ---------------------------------------------------------------- driving and decision
def committed_in_git(committed: Path, predictions_commit: str):
    """The committed copy must be tracked in the predictions commit and unchanged since."""
    relative = committed.resolve().relative_to(ROOT).as_posix()
    for name in PREDICTION_FILES:
        if previous.subprocess.run(['git', 'cat-file', '-e', f'{predictions_commit}:{relative}/{name}'],
                                   cwd=ROOT, capture_output=True).returncode:
            raise ValueError(f'{relative}/{name} is not in the predictions commit')
    if previous.subprocess.run(['git', 'diff', '--quiet', predictions_commit, 'HEAD', '--', relative],
                               cwd=ROOT).returncode:
        raise ValueError('committed predictions changed after the predictions commit')


def verify_committed_predictions(output: Path, committed: Path, predictions_commit: str,
                                 prereg_commit: str):
    """Raw prediction files, replay paths, inputs, sources and rule must all match what was
    committed before driving."""
    committed_in_git(committed, predictions_commit)
    for name in PREDICTION_FILES:
        if previous.digest(output / name) != previous.digest(committed / name):
            raise ValueError(f'{name} differs from the committed predictions')
    protocol = json.loads((committed / 'protocol_predict.json').read_text(encoding='utf-8'))
    paths = {p.name: previous.digest(p) for p in sorted((output / 'paths').iterdir())}
    committed_paths = {p.name: previous.digest(p) for p in sorted((committed / 'paths').iterdir())}
    if not paths == committed_paths == protocol['paths_sha256']:
        raise ValueError('replay path files differ from the committed predictions')
    inputs = {p.relative_to(output).as_posix(): previous.digest(p)
              for p in sorted((output / 'inputs').rglob('*')) if p.is_file()}
    if inputs != protocol['input_sha256']:
        raise ValueError('input files differ from the committed predictions')
    if {previous.rel(p): previous.digest(p) for p in source_files()} != protocol['source_sha256']:
        raise ValueError('source files differ from the predict phase')
    if protocol['decision_rule'] != DECISION_RULE or protocol['prereg_commit'] != prereg_commit:
        raise ValueError('decision rule or pre-registration commit differs from the predict phase')
    recompute_predictions(output)
    return protocol


def drive_case(output: Path, scenario: Path, case: str):
    target = output / 'batches' / case
    target.mkdir(parents=True)
    summary = target / 'comparison.csv'
    command = [str(scenario), '--output', str(summary), '--planners', ASTAR,
               '--simulation-seeds', *map(str, SIMULATION_SEEDS)]
    for plugin, classname in REPLAY:
        command += ['--custom-planner', f'{plugin}:{classname}']
    for setting, value in NOISE.items():
        command += ['--' + setting, str(value)]
    os.environ['RACEPLAN_REPLAY_FILE'] = str(output / 'paths' / f'{case}.json')
    try:
        development.experiment(command)
    finally:
        os.environ.pop('RACEPLAN_REPLAY_FILE', None)
    development.analyze([str(summary), '--baseline', ASTAR, '--output-dir', str(target / 'analysis')])
    driven = defaultdict(list)
    for row in previous.read_csv(target / 'comparison_paths.csv'):
        driven[row['plan_id']].append([float(row['x_m']), float(row['y_m']), float(row['yaw_rad'])])
    manifest = json.loads((target / 'comparison_manifest.json').read_text(encoding='utf-8'))
    if manifest['inflation_radius_m'] != 0.0:
        raise ValueError(f'{case}: driving must use the physical map')
    return previous.read_csv(target / 'analysis/episodes.csv'), driven


def check_driven(case: str, record, episodes, driven):
    """Driven paths and planning statuses must be exactly the frozen ones."""
    for name in PLANNERS:
        plan = record['plans'][name]
        rows = [r for r in episodes if r['planner'] == name]
        if sorted(int(r['simulation_seed']) for r in rows) != list(SIMULATION_SEEDS):
            raise ValueError(f'{case}/{name}: episodes do not cover the simulation seeds')
        if {r['planning_status'] for r in rows} != {plan['status']}:
            raise ValueError(f'{case}/{name}: planning status differs from the frozen plan')
        if [[round(v, 9) for v in p] for p in driven.get(name, [])] != \
                [[round(v, 9) for v in p] for p in plan['poses']]:
            raise ValueError(f'{case}/{name}: driven path differs from the frozen path')


def bootstrap_lower(y, predicted, maps, resamples=BOOTSTRAP_RESAMPLES, seed=BOOTSTRAP_SEED):
    """2.5th percentile of balanced accuracy over map-cluster resamples; resamples that miss
    a class are dropped and counted."""
    y, predicted, maps = np.asarray(y, bool), np.asarray(predicted, bool), np.asarray(maps)
    groups = {m: np.flatnonzero(maps == m) for m in sorted(set(maps))}
    names = sorted(groups)
    rng = np.random.default_rng(seed)
    values, dropped = [], 0
    for _ in range(resamples):
        index = np.concatenate([groups[names[i]] for i in rng.integers(0, len(names), len(names))])
        if y[index].all() or not y[index].any():
            dropped += 1
            continue
        values.append(rule_dev.balanced_accuracy(y[index], predicted[index]))
    lower = float(np.percentile(values, 2.5)) if values else None
    return lower, dropped


def decide(rows):
    """(a) seen-planner verdict and (b) unseen-planner precision; see DECISION_RULE."""
    primary = [r for r in rows if r['primary'] and r['reached'] is not None]
    seen = [r for r in primary if r['planner'] in SEEN]
    unseen = [r for r in primary if r['planner'] == INFLATED]

    def arrays(units):
        return (np.array([r['reached'] for r in units], bool),
                np.array([r['rule_predicts_reached'] for r in units], bool),
                np.array([r['baseline_predicts_reached'] for r in units], bool))

    def ba(y, p):
        return rule_dev.balanced_accuracy(y, p) if y.any() and not y.all() else float('nan')

    y_all, rule_all, _ = arrays(primary)
    y_seen, rule_seen, base_seen = arrays(seen)
    counts = {'reached': int(y_seen.sum()), 'not_reached': int((~y_seen).sum())}
    rule_ba_all = ba(y_all, rule_all)
    rule_ba_seen, base_ba_seen = ba(y_seen, rule_seen), ba(y_seen, base_seen)
    lower, dropped = (bootstrap_lower(y_seen, rule_seen, [r['map_id'] for r in seen])
                      if y_seen.any() and not y_seen.all() else (None, 0))
    unmet = []
    if min(counts.values()) < MIN_CLASS_UNITS:
        verdict, unmet = 'undecidable', [f'seen class units >= {MIN_CLASS_UNITS}']
    else:
        if not rule_ba_seen >= MIN_BALANCED_ACCURACY - TOLERANCE:
            unmet.append(f'seen rule balanced accuracy >= {MIN_BALANCED_ACCURACY}')
        if lower is None or not lower > MIN_BOOTSTRAP_LOWER:
            unmet.append(f'seen bootstrap 2.5th percentile > {MIN_BOOTSTRAP_LOWER}')
        if not rule_ba_seen - base_ba_seen >= MIN_MARGIN_OVER_BASELINE - TOLERANCE:
            unmet.append(f'seen margin over baseline >= {MIN_MARGIN_OVER_BASELINE}')
        verdict = 'not_supported' if unmet else 'supported'
    y_unseen, rule_unseen, _ = arrays(unseen)
    predicted = int(rule_unseen.sum())
    precision = float(y_unseen[rule_unseen].mean()) if predicted else None
    if predicted < MIN_UNSEEN_PREDICTED:
        unseen_verdict = 'untested'
    elif precision >= MIN_UNSEEN_PRECISION - TOLERANCE:
        unseen_verdict = 'confirmed'
    else:
        unseen_verdict = 'refuted'
    interpretation = (INTERPRETATION[verdict, unseen_verdict] if verdict == 'supported'
                      else INTERPRETATION[verdict])
    return {'rule': DECISION_RULE, 'primary_units': len(primary), 'seen_primary_units': len(seen),
            'seen_class_counts': counts, 'maps': len({r['map_id'] for r in primary}),
            'rule_balanced_accuracy_all_primary': rule_dev._finite(rule_ba_all),
            'rule_balanced_accuracy_seen': rule_dev._finite(rule_ba_seen),
            'baseline_balanced_accuracy_seen': rule_dev._finite(base_ba_seen),
            'seen_margin': rule_dev._finite(rule_ba_seen - base_ba_seen),
            'bootstrap_lower': lower, 'bootstrap_dropped_resamples': dropped,
            'unmet_conditions': unmet, 'verdict': verdict, 'follow_up': FOLLOW_UP[verdict],
            'unseen_planner': {'units': len(unseen), 'predicted_reached': predicted,
                               'precision_reached': precision, 'verdict': unseen_verdict},
            'interpretation': interpretation}


def describe(rows, episodes):
    """Descriptive tables; none of these enter the verdict."""
    labelled = [r for r in rows if r['reached'] is not None]

    def score(units):
        if not units:
            return None
        y = np.array([u['reached'] for u in units], bool)
        p = np.array([u['rule_predicts_reached'] for u in units], bool)
        return {'units': len(units), 'reached': int(y.sum()), 'predicted_reached': int(p.sum()),
                'correct': int((y == p).sum()),
                'precision_reached': float(y[p].mean()) if p.any() else None,
                'balanced_accuracy': (rule_dev.balanced_accuracy(y, p)
                                      if y.any() and not y.all() else None)}

    per_planner = {name: score([r for r in labelled if r['planner'] == name]) for name in PLANNERS}
    bands = defaultdict(lambda: [0, 0])
    for row in {r['case']: r for r in rows}.values():
        reached = [r['reached'] for r in labelled if r['case'] == row['case']]
        band = ('<1.0' if row['query_maximin_w'] < 1.0 else '1.0-1.5' if row['query_maximin_w'] < 1.5
                else '1.5-2.0' if row['query_maximin_w'] < 2.0 else '>=2.0')
        bands[band][0] += 1
        bands[band][1] += any(reached)
    phases = Counter()
    for episode in episodes:
        phase = rule_dev.collision_phase(episode)
        if phase:
            phases[f"{episode['planner']}/{phase}"] += 1
    return {
        'all_units': score(labelled),
        'same_as_astar_units': score([r for r in labelled if not r['primary']]),
        'per_planner': per_planner,
        'bottleneck_band_1.25_1.50': score([r for r in labelled if r['primary']
                                            and BAND[0] <= r['bottleneck_w'] <= BAND[1]]),
        'excluded_planning_failures': dict(Counter(r['planner'] for r in rows
                                                   if r['planning_status'] != 'success')),
        'query_maximin_band_queries_and_reached_by_any': {k: v for k, v in sorted(bands.items())},
        'collision_phase_counts': dict(sorted(phases.items())),
    }


def drive(output: Path, prereg_commit: str, predictions_commit: str, committed: Path = COMMITTED):
    state = previous.repository_state(predictions_commit)
    prereg = previous.git('rev-parse', '--verify', f'{prereg_commit}^{{commit}}')
    if previous.subprocess.run(['git', 'merge-base', '--is-ancestor', prereg,
                                state['prereg_commit']], cwd=ROOT).returncode:
        raise ValueError('pre-registration commit is not an ancestor of the predictions commit')
    if (output / 'decision.json').exists() or (output / 'drive_start.json').exists():
        raise ValueError('this output was already driven')
    protocol = verify_committed_predictions(output, committed, state['prereg_commit'], prereg)
    started = perf_counter()
    previous.write_json(output / 'drive_start.json', {**state, 'prereg_commit': prereg,
                                                      'predictions_commit': state['prereg_commit'],
                                                      'phase': 'drive'})
    stage = 'drive'
    try:
        rows = [{**r, 'primary': r['primary'] == 'True',
                 'rule_predicts_reached': r['rule_predicts_reached'] == 'True',
                 'baseline_predicts_reached': r['baseline_predicts_reached'] == 'True',
                 'query_maximin_w': float(r['query_maximin_w']),
                 'bottleneck_w': float(r['bottleneck_w']) if r['bottleneck_w'] else None,
                 'reached': None}
                for r in previous.read_csv(output / 'predictions.csv')]
        episodes = []
        for case in sorted({r['case'] for r in rows}):
            stage = case
            seed_folder, query = case.split('__')
            scenario = output / 'inputs' / seed_folder / f'{query}.yaml'
            record = json.loads((output / 'paths' / f'{case}.json').read_text(encoding='utf-8'))
            local, driven = drive_case(output, scenario, case)
            check_driven(case, record, local, driven)
            episodes += [{'case': case, **e} for e in local]
            for row in rows:
                if row['case'] == case and row['planning_status'] == 'success':
                    reached = sum(e['failure_class'] == 'reached' for e in local
                                  if e['planner'] == row['planner'])
                    row['reached'] = reached >= 2
        stage = 'decide'
        decision = decide(rows)
        decision['descriptive'] = describe(rows, episodes)
        previous.write_csv(output / 'episodes.csv', episodes)
        previous.write_csv(output / 'labelled.csv', rows)
        previous.write_json(output / 'protocol_drive.json', {
            **state, 'prereg_commit': prereg, 'predictions_commit': state['prereg_commit'],
            'uv_lock_sha256': previous.digest(ROOT / 'uv.lock'),
            'python': sys.version.split()[0], 'platform': platform.platform(),
            'source_sha256': protocol['source_sha256'], 'decision_rule': DECISION_RULE,
            'simulation_seeds': list(SIMULATION_SEEDS), 'noise': NOISE,
            'collision_grid': 'physical map for every planner (inflation_radius_m 0)',
            'episodes': len(episodes), 'wall_time_s': perf_counter() - started})
        previous.write_json(output / 'decision.json', decision)
    except BaseException as exc:
        previous.write_json(output / 'aborted.json', {
            **state, 'phase': 'drive', 'stage': stage, 'error': f'{type(exc).__name__}: {exc}',
            'follow_up': FOLLOW_UP['aborted'], 'wall_time_s': perf_counter() - started})
        raise
    return decision


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('predict', 'drive'))
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--prereg-commit', required=True)
    parser.add_argument('--predictions-commit', help='commit holding the predictions (drive phase)')
    args = parser.parse_args(argv)
    if args.phase == 'predict':
        rows = predict(args.output_dir.resolve(), args.prereg_commit)
        print(json.dumps(Counter((r['planner'], r['planning_status']) for r in rows).most_common(),
                         default=str))
    else:
        if not args.predictions_commit:
            parser.error('drive needs --predictions-commit')
        decision = drive(args.output_dir.resolve(), args.prereg_commit, args.predictions_commit)
        print(json.dumps({k: v for k, v in decision.items() if k != 'rule'}, indent=2,
                         allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
