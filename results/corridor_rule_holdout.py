"""Held-out test of the frozen failure rule on corridor-width-controlled maps (steering step 3').

Pre-registered in docs/CORRIDOR_RULE_HOLDOUT.md under research policy v2.  A new generator
(``generate``) builds 0.1 m maps with three walls; each wall has one gap and exactly one gap per
map has the band width (0.4 / 0.5 / 0.7 m, i.e. 1.29 / 1.61 / 2.26 vehicle widths), so the
environment bottleneck spans the frozen threshold (1.364).  The two phases, the replayed
driving and the integrity checks are those of step 2 (``results/failure_rule_holdout.py``,
reused unchanged).  Two pre-registered questions: (a) do seen-planner paths that keep W/2 but
fall below the threshold still fail (lower side, a replication), and (b) in the mid band
(1.36-1.94 W) do paths the rule predicts to reach actually reach (upper side, new).
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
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

from raceplan.common import OccupancyGrid, Pose2D
from raceplan.defaults import baseline_vehicle
from raceplan.metrics import Clearance

ROOT = Path(__file__).resolve().parents[1]


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


step2 = _load('_failure_rule_holdout_for_corridor', 'results/failure_rule_holdout.py')
rule_dev, development, previous, identity = (step2.rule_dev, step2.development, step2.previous,
                                             step2.identity)

RESOLUTION = 0.1
SHAPE = (72, 104)                       # 7.2 m x 10.4 m, the step-2 map extent
BANDS = (('narrow', 0.4), ('mid', 0.5), ('wide', 0.7))
WIDE_GAP = (0.9, 1.4)                   # the two non-band gaps of every map
POOL_SEEDS = tuple(range(2186, 3000))   # scanned in order until every band quota is full
GENERATOR_DEV_SEEDS = tuple(range(3000, 3006))   # generator check: planning only, never driven
SMOKE_SEEDS = (1993, 1994)              # this runner's tests only
PER_BAND = 8
MIN_BAND_QUERIES = 12                   # generation check only; queries rarely fail to generate
SIMULATION_SEEDS = (61, 62, 63)
NOISE = step2.NOISE
TIMEOUT = step2.TIMEOUT
PLANNERS, SEEN, INFLATED, ASTAR = step2.PLANNERS, step2.SEEN, step2.INFLATED, step2.ASTAR
MIN_LOWER_UNITS = 12
MIN_LOWER_CLUSTERS = 6
MIN_FAILURE_RATE = 0.75
MIN_BOOTSTRAP_LOWER = 0.50
MIN_UPPER_PREDICTED = 8
MIN_UPPER_MAPS = 4
MIN_UPPER_PRECISION = 0.80
RULE_THRESHOLD = step2.frozen_rule()['threshold']   # root split of the frozen rule (bottleneck_w)
LOWER_BANDS = ('mid', 'wide')           # environments >= 1.36 W, like step 2; narrow is reported only
MIN_CONTROL_UNITS = 8
MIN_CONTROL_MAPS = 4
MIN_CONTROL_GAP = 0.25                  # wide control reached share minus mid precision
MIN_BAND_STATUS_UNITS = 8
OVERLAP_THRESHOLD = 1.0                 # bottleneck_w >= 1: centreline keeps W/2, no geometric overlap
TOLERANCE = 1e-9
DECISION_RULE = (
    'Primary units: query x planner with a stored path not identical (x, y) to the raw A* path of '
    'the same query; label reached iff >= 2 of 3 seeds reached. (a) Lower side: seen-planner '
    '(hybrid_astar, smoothed_low_clearance) primary units in the mid and wide bands with bottleneck_w >= '
    f'{OVERLAP_THRESHOLD} that the frozen rule predicts not to reach (no geometric overlap, below '
    f'the threshold). Undecidable if any band has fewer than {MIN_BAND_QUERIES} queries, or there '
    f'are fewer than {MIN_LOWER_UNITS} such units or fewer than {MIN_LOWER_CLUSTERS} clusters '
    '(maps, merged when they share an identical raw A* path). Supported iff their failure rate >= '
    f'{MIN_FAILURE_RATE} (tolerance {TOLERANCE}) and the 2.5th percentile of '
    f'{step2.BOOTSTRAP_RESAMPLES} cluster bootstrap resamples (seed {step2.BOOTSTRAP_SEED}) of that '
    f'rate > {MIN_BOOTSTRAP_LOWER}; otherwise not_supported. (b) Upper side: primary units of any '
    f'planner in the mid band with bottleneck_w > {RULE_THRESHOLD} (the rule predicts reach above '
    'its threshold; low-curvature exception units are reported separately). Untested if fewer '
    f'than {MIN_UPPER_PREDICTED} units or fewer than {MIN_UPPER_MAPS} maps; confirmed iff precision '
    f'>= {MIN_UPPER_PRECISION} (tolerance {TOLERANCE}); otherwise refuted. The refuted '
    'interpretation uses the wide-band control (units with bottleneck_w above the threshold in '
    f'the wide band, at least {MIN_CONTROL_UNITS} units on {MIN_CONTROL_MAPS} maps): corridor if '
    f'its reached share >= {MIN_UPPER_PRECISION} and exceeds the mid precision by >= '
    f'{MIN_CONTROL_GAP}; clearance if its share < {MIN_UPPER_PRECISION} and exceeds the mid '
    f'precision by < {MIN_CONTROL_GAP}; ambiguous otherwise. Both (a) and (b) verdicts are reported.'
)
FOLLOW_UP = {
    'supported': 'record; next direction needs a steering check and user approval',
    'not_supported': 'record negative; next direction needs a steering check and user approval',
    'undecidable': 'record; no rerun with these seeds',
    'aborted': 'record only; no rerun with these seeds',
}
INTERPRETATION = {
    'supported': 'paths that keep W/2 but stay below the threshold mostly fail on wall-gap maps too '
                 '(replication of step 2; expected from step-2 labels)',
    'not_supported': 'the failure rate of below-threshold paths, or its cluster bootstrap bound, '
                     'falls short of the registered level on these maps (see unmet_conditions); '
                     'family and grid resolution changed together and cannot be separated',
    'undecidable': 'too few below-threshold seen-planner units or clusters',
    'confirmed': 'in 1.61 W corridors, threshold-clearing paths (in practice the inflated A* centre '
                 'path) reach',
    'refuted_corridor': 'in 1.61 W corridors the precision of reach predictions is below 0.80 while '
                        'the same clearance reaches in 2.26 W corridors (at least 0.80, 0.25 '
                        'higher): corridor width matters beyond path clearance',
    'refuted_clearance': 'the precision of reach predictions is below 0.80 in both 1.61 W and 2.26 W '
                         'corridors and the control is not 0.25 higher than the mid band: the '
                         'threshold does not transfer to this family or resolution',
    'refuted_ambiguous_small': 'the precision of reach predictions in 1.61 W corridors is below '
                               '0.80; the wide-band control is too small to separate corridor '
                               'width from clearance',
    'refuted_ambiguous_mixed': 'the precision of reach predictions in 1.61 W corridors is below '
                               '0.80; the wide-band control fits neither the corridor nor the '
                               'clearance pattern, so the two cannot be separated',
    'untested': 'too few threshold-clearing paths in the mid band',
}
PREDICTION_FILES = step2.PREDICTION_FILES
COMMITTED = ROOT / 'results/analysis/corridor_rule_holdout_20261202/predict'


# ---------------------------------------------------------------- generator
def snap(value: float, step: float = RESOLUTION) -> float:
    return round(round(value / step) * step, 10)


def rasterize(rectangles):
    yy, xx = np.indices(SHAPE)
    left, bottom = xx * RESOLUTION, yy * RESOLUTION
    occupied = np.zeros(SHAPE, dtype=bool)
    for x0, y0, x1, y1 in rectangles:
        occupied |= ((left < x1 - 1e-9) & (left + RESOLUTION > x0 + 1e-9)
                     & (bottom < y1 - 1e-9) & (bottom + RESOLUTION > y0 + 1e-9))
    return occupied


def band_of(seed: int):
    return BANDS[(seed - POOL_SEEDS[0]) % len(BANDS)]


def generate(seed: int):
    """Three walls across the map, one gap each; one gap has the band width."""
    if seed in development.DEV_SEEDS or seed in step2.EARLIER_HOLDOUT_SEEDS:
        raise ValueError('exposed seed')
    rng = np.random.default_rng(seed)
    band, width = band_of(seed)
    rectangles = [(0, 0, 10.4, 0.2), (0, 7.0, 10.4, 7.2), (0, 0, 0.2, 7.2), (10.2, 0, 10.4, 7.2)]
    narrow = int(rng.integers(3))
    gaps = []
    for index, base in enumerate((2.6, 5.2, 7.8)):
        x = snap(base + rng.uniform(-0.3, 0.3))
        thickness = snap(rng.uniform(0.2, 0.4))
        gap = width if index == narrow else snap(rng.uniform(*WIDE_GAP))
        low = snap(snap(rng.uniform(1.2, 6.0)) - gap / 2)
        high = round(low + gap, 10)
        rectangles += [(x, 0.2, x + thickness, low), (x, high, x + thickness, 7.0)]
        gaps.append({'x': x, 'thickness': thickness, 'low': low, 'high': high})
    grid = OccupancyGrid(rasterize(rectangles), RESOLUTION)
    clearance = Clearance(grid)
    queries = []
    for _ in range(2):
        for _ in range(50):
            start = Pose2D(1.0, snap(rng.uniform(1.0, 6.2), 0.1), 0.0)
            goal = Pose2D(9.4, snap(rng.uniform(1.0, 6.2), 0.1), 0.0)
            if all(clearance.footprint(pose, baseline_vehicle())
                   >= development.MIN_ENDPOINT_CLEARANCE_M for pose in (start, goal)):
                queries.append((start, goal))
                break
        else:
            queries.append(None)
    return band, grid, queries, {'rectangles_m': rectangles, 'gaps': gaps, 'band_gap_m': width}


def inventory():
    grids, queries = step2.inventory()
    for seed in GENERATOR_DEV_SEEDS + SMOKE_SEEDS:
        _, grid, pairs, _ = generate(seed)
        grids[f'corridor generated seed {seed}'] = grid
        queries |= {identity.query_fingerprint_v2(grid, *pair) for pair in pairs if pair is not None}
    return grids, queries


def build_pool(seeds, inventory_, per_band=PER_BAND):
    """First ``per_band`` novel maps of each band in seed order; skipped seeds are recorded."""
    grids, queries = inventory_
    grids = dict(grids)
    kept, report, skipped = {}, [], []
    counts = Counter()
    seed = None
    for seed in seeds:
        band, grid, pairs, geometry = generate(seed)
        if counts[band] >= per_band:
            continue
        rows, bad = development.novelty({seed: (band, grid, [p for p in pairs if p], None)},
                                        (grids, queries))
        if bad:
            skipped.append(rows[0])
            continue
        kept[seed] = (band, grid, pairs, geometry)
        report += rows
        grids[f'pool seed {seed}'] = grid
        counts[band] += 1
        if all(counts[name] >= per_band for name, _ in BANDS):
            break
    return kept, report, skipped, seed


def write_inputs(folder: Path, pool):
    scenarios, unavailable = [], []
    for seed, (band, grid, pairs, geometry) in sorted(pool.items()):
        member = folder / f'seed{seed}_{band}'
        member.mkdir(parents=True)
        image = np.flipud(np.where(grid.occupied, 0, 255)).astype('uint8')
        Image.fromarray(image).save(member / 'map.pgm')
        (member / 'map.yaml').write_text(yaml.safe_dump({
            'image': 'map.pgm', 'resolution': RESOLUTION, 'origin': [0.0, 0.0, 0.0],
            'license': 'CC0-1.0', 'source': f'RacePlan corridor held-out generator seed {seed}'}),
            encoding='utf-8')
        previous.write_json(member / 'geometry.json', geometry)
        for index, pair in enumerate(pairs):
            if pair is None:
                unavailable.append(f'{seed}/q{index}')
                continue
            start, goal = pair
            scenario = member / f'q{index}.yaml'
            scenario.write_text(yaml.safe_dump({
                'name': f'seed{seed}_{band}_q{index}', 'map': 'map.yaml',
                'start': [start.x, start.y, start.yaw], 'goal': [goal.x, goal.y, goal.yaw],
                'map_seed': seed, 'simulation_seed': SIMULATION_SEEDS[0], 'timeout_s': TIMEOUT}),
                encoding='utf-8')
            identity.validate_scenario_roundtrip(grid, start, goal, scenario)
            scenarios.append(scenario)
    return scenarios, unavailable


def source_files():
    return step2.source_files() + [Path(__file__).resolve(), ROOT / 'results/failure_rule_holdout.py']


# ---------------------------------------------------------------- predict
def predict(output: Path, prereg_commit: str, pool_seeds=POOL_SEEDS, per_band=PER_BAND):
    if output.exists():
        raise ValueError('output directory already exists')
    if COMMITTED.exists():
        raise ValueError('predictions were already committed; the predict phase runs once')
    if set(pool_seeds) & set(GENERATOR_DEV_SEEDS + tuple(range(2108, 2186))):
        raise ValueError('pool overlaps generator development or step-2 held-out seeds (2108-2185)')
    state = previous.repository_state(prereg_commit)
    tree, baseline = step2.frozen_rule(), step2.frozen_baseline()
    output.mkdir(parents=True)
    started = perf_counter()
    previous.write_json(output / 'run_start.json', {**state, 'phase': 'predict'})
    stage = 'pool'
    try:
        pool, report, skipped, last = build_pool(pool_seeds, inventory(), per_band)
        previous.write_json(output / 'novelty.json', {
            'members': report, 'skipped_near_or_exact_duplicates': skipped,
            'near_duplicate_iou': development.NEAR_DUPLICATE_IOU, 'per_band': per_band,
            'scanned_seeds': [min(pool_seeds), last]})
        scenarios, unavailable = write_inputs(output / 'inputs', pool)
        stage = 'plan'
        rows, queries = [], []
        (output / 'paths').mkdir()
        for scenario in scenarios:
            record, loaded, grid = step2.plan_case(scenario)
            previous.write_json(output / 'paths' / f'{step2.case_name(scenario)}.json', record)
            local, query = step2.case_rows(scenario, record, loaded, grid, tree, baseline)
            rows += local
            queries.append(query)
        previous.write_csv(output / 'predictions.csv', rows)
        previous.write_csv(output / 'queries.csv', queries)
        protocol = {
            'kind': 'corridor_held_out_prediction_phase',
            'policy': "research policy v2; steering step 3'", **state,
            'uv_lock_sha256': previous.digest(ROOT / 'uv.lock'),
            'python': sys.version.split()[0], 'platform': platform.platform(),
            'scanned_seeds_consumed': [min(pool_seeds), last], 'pool_kept': sorted(pool),
            'unavailable_queries': unavailable, 'queries': len(scenarios),
            'bands': dict(BANDS), 'resolution_m': RESOLUTION, 'planners': list(PLANNERS),
            'timeout_s': TIMEOUT, 'rule_sha256': step2.RULE_SHA256,
            'dev_features_sha256': step2.DEV_FEATURES_SHA256, 'frozen_baseline': baseline,
            'decision_rule': DECISION_RULE,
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


# ---------------------------------------------------------------- drive
def verify_committed_predictions(output: Path, committed: Path, predictions_commit: str,
                                 prereg_commit: str):
    step2.committed_in_git(committed, predictions_commit)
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
    step2.recompute_predictions(output)
    return protocol


def drive_case(output: Path, scenario: Path, case: str):
    target = output / 'batches' / case
    target.mkdir(parents=True)
    summary = target / 'comparison.csv'
    command = [str(scenario), '--output', str(summary), '--planners', ASTAR,
               '--simulation-seeds', *map(str, SIMULATION_SEEDS)]
    for plugin, classname in step2.REPLAY:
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


def clusters(rows, astar_paths):
    """Map ids merged when two maps share an identical raw A* path (union-find)."""
    parent = {r['map_id']: r['map_id'] for r in rows}

    def find(item):
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    by_path = defaultdict(list)
    for case, (map_id, path) in astar_paths.items():
        if path:
            by_path[json.dumps([[p[0], p[1]] for p in path])].append(map_id)
    for maps in by_path.values():
        for other in maps[1:]:
            parent[find(other)] = find(maps[0])
    return {r['map_id']: find(r['map_id']) for r in rows}


def bootstrap_rate_lower(values, cluster_ids, resamples=step2.BOOTSTRAP_RESAMPLES,
                         seed=step2.BOOTSTRAP_SEED):
    """2.5th percentile of a proportion over cluster resamples (clusters drawn with replacement)."""
    values, cluster_ids = np.asarray(values, float), np.asarray(cluster_ids)
    groups = [np.flatnonzero(cluster_ids == c) for c in sorted(set(cluster_ids))]
    rng = np.random.default_rng(seed)
    rates = [values[np.concatenate([groups[i] for i in rng.integers(0, len(groups), len(groups))])].mean()
             for _ in range(resamples)]
    return float(np.percentile(rates, 2.5))


def decide(rows, band_queries, cluster_of):
    labelled = [r for r in rows if r['primary'] and r['reached'] is not None]
    seen = [r for r in labelled if r['planner'] in SEEN]
    lower_units = [r for r in seen if r['band'] in LOWER_BANDS and r['bottleneck_w'] >= OVERLAP_THRESHOLD
                   and not r['rule_predicts_reached']]
    failed = np.array([not r['reached'] for r in lower_units], float)
    lower_clusters = [cluster_of[r['map_id']] for r in lower_units]
    failure_rate = float(failed.mean()) if len(failed) else None
    short = [band for band, count in band_queries.items() if count < MIN_BAND_QUERIES]
    unmet = [f'band {band} queries >= {MIN_BAND_QUERIES}' for band in short]
    if len(lower_units) < MIN_LOWER_UNITS:
        unmet.append(f'below-threshold units >= {MIN_LOWER_UNITS}')
    if len(set(lower_clusters)) < MIN_LOWER_CLUSTERS:
        unmet.append(f'below-threshold clusters >= {MIN_LOWER_CLUSTERS}')
    lower_bound = None
    if unmet:
        verdict = 'undecidable'
    else:
        lower_bound = bootstrap_rate_lower(failed, lower_clusters)
        if not failure_rate >= MIN_FAILURE_RATE - TOLERANCE:
            unmet.append(f'failure rate >= {MIN_FAILURE_RATE}')
        if not lower_bound > MIN_BOOTSTRAP_LOWER:
            unmet.append(f'bootstrap 2.5th percentile > {MIN_BOOTSTRAP_LOWER}')
        verdict = 'not_supported' if unmet else 'supported'

    upper = [r for r in labelled if r['band'] == 'mid' and r['bottleneck_w'] > RULE_THRESHOLD]
    exception = [r for r in labelled if r['band'] == 'mid' and r['rule_predicts_reached']
                 and r['bottleneck_w'] <= RULE_THRESHOLD]
    precision = float(np.mean([r['reached'] for r in upper])) if upper else None
    upper_maps = {r['map_id'] for r in upper}
    if len(upper) < MIN_UPPER_PREDICTED or len(upper_maps) < MIN_UPPER_MAPS:
        upper_verdict = 'untested'
    elif precision >= MIN_UPPER_PRECISION - TOLERANCE:
        upper_verdict = 'confirmed'
    else:
        upper_verdict = 'refuted'
    control = [r for r in labelled if r['band'] == 'wide' and r['bottleneck_w'] > RULE_THRESHOLD]
    control_rate = float(np.mean([r['reached'] for r in control])) if control else None
    control_maps = len({r['map_id'] for r in control})
    if upper_verdict != 'refuted':
        upper_interpretation = INTERPRETATION[upper_verdict]
    elif len(control) < MIN_CONTROL_UNITS or control_maps < MIN_CONTROL_MAPS:
        upper_interpretation = INTERPRETATION['refuted_ambiguous_small']
    elif (control_rate >= MIN_UPPER_PRECISION - TOLERANCE
          and control_rate - precision >= MIN_CONTROL_GAP - TOLERANCE):
        upper_interpretation = INTERPRETATION['refuted_corridor']
    elif (control_rate < MIN_UPPER_PRECISION - TOLERANCE
          and control_rate - precision < MIN_CONTROL_GAP - TOLERANCE):
        upper_interpretation = INTERPRETATION['refuted_clearance']
    else:
        upper_interpretation = INTERPRETATION['refuted_ambiguous_mixed']
    mid_below = [r for r in seen if r['band'] == 'mid' and r['bottleneck_w'] >= OVERLAP_THRESHOLD
                 and not r['rule_predicts_reached']]
    below_by_band = {}
    for band, _ in BANDS:
        units = [r for r in seen if r['band'] == band and r['bottleneck_w'] >= OVERLAP_THRESHOLD
                 and not r['rule_predicts_reached']]
        below_by_band[band] = {'units': len(units), 'failed': sum(not r['reached'] for r in units)}

    y = np.array([r['reached'] for r in seen], bool)

    def ba(predicted):
        return (rule_dev._finite(rule_dev.balanced_accuracy(y, np.array(predicted, bool)))
                if y.any() and not y.all() else None)

    return {'rule': DECISION_RULE, 'band_queries': band_queries,
            'clusters': len(set(cluster_of.values())), 'maps': len(cluster_of),
            'lower_side': {'units': len(lower_units), 'clusters': len(set(lower_clusters)),
                           'failure_rate': failure_rate, 'bootstrap_lower': lower_bound,
                           'unmet_conditions': unmet, 'verdict': verdict,
                           'interpretation': INTERPRETATION[verdict],
                           'below_threshold_by_band': below_by_band},
            'upper_side': {'units': len(upper), 'maps': len(upper_maps),
                           'by_planner': dict(Counter(r['planner'] for r in upper)),
                           'precision_reached': precision, 'verdict': upper_verdict,
                           'interpretation': upper_interpretation,
                           'wide_band_control': {'units': len(control), 'maps': control_maps,
                                                 'reached_share': control_rate,
                                                 'by_planner': dict(Counter(r['planner'] for r in control)),
                                                 'bottleneck_w_range': ([min(r['bottleneck_w'] for r in control),
                                                                         max(r['bottleneck_w'] for r in control)]
                                                                        if control else None)},
                           'per_map_reached': {m: [r['reached'] for r in upper if r['map_id'] == m]
                                               for m in sorted(upper_maps)},
                           'low_curvature_exception_units': {
                               'units': len(exception),
                               'reached': sum(r['reached'] for r in exception)},
                           'mid_band_below_threshold_seen': {
                               'units': len(mid_below),
                               'failed': sum(not r['reached'] for r in mid_below)}},
            'verdict': verdict, 'upper_verdict': upper_verdict, 'follow_up': FOLLOW_UP[verdict],
            'descriptive_seen_balanced_accuracy': {
                'units': len(seen),
                'rule': ba([r['rule_predicts_reached'] for r in seen]),
                'planner_name': ba([r['baseline_predicts_reached'] for r in seen]),
                'no_overlap': ba([r['bottleneck_w'] >= OVERLAP_THRESHOLD for r in seen]),
                'environment_maximin': ba([r['query_maximin_w'] > RULE_THRESHOLD for r in seen])}}


def describe(rows, episodes, band_of_case):
    """Per-band and per-planner tables; none of these enter the verdict."""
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

    bands = {}
    for band, _ in BANDS:
        cases = {c for c, b in band_of_case.items() if b == band}
        planners = {}
        for name in PLANNERS:
            planned = [r for r in rows if r['case'] in cases and r['planner'] == name]
            reached = [r for r in labelled if r['case'] in cases and r['planner'] == name and r['reached']]
            planners[name] = {'queries': len(planned),
                              'planned': sum(r['planning_status'] == 'success' for r in planned),
                              'reached': len(reached)}
        seen_primary = [r for r in labelled if r['case'] in cases and r['primary'] and r['planner'] in SEEN]
        rule_score = score(seen_primary)
        if not rule_score or rule_score['units'] < MIN_BAND_STATUS_UNITS:
            breaks = 'untested'
        else:
            breaks = 'breaks' if rule_score['correct'] / rule_score['units'] < 0.5 else 'holds'
        bands[band] = {'queries': len(cases), 'planners': planners, 'seen_primary_rule': rule_score,
                       'rule_status': breaks,
                       'all_primary_rule': score([r for r in labelled if r['case'] in cases
                                                  and r['primary']])}
    phases = Counter()
    for episode in episodes:
        phase = rule_dev.collision_phase(episode)
        if phase:
            phases[f"{band_of_case[episode['case']]}/{episode['planner']}/{phase}"] += 1
    return {'bands': bands,
            'per_planner_all_units': {n: score([r for r in labelled if r['planner'] == n]) for n in PLANNERS},
            'unseen_planner_primary': score([r for r in labelled if r['primary'] and r['planner'] == INFLATED]),
            'excluded_planning_failures': dict(Counter(r['planner'] for r in rows
                                                       if r['planning_status'] != 'success')),
            'collision_phase_counts': dict(sorted(phases.items()))}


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
        queries = previous.read_csv(output / 'queries.csv')
        band_of_case = {q['case']: q['family'] for q in queries}
        band_queries = {band: sum(b == band for b in band_of_case.values()) for band, _ in BANDS}
        rows = [{**r, 'primary': r['primary'] == 'True',
                 'rule_predicts_reached': r['rule_predicts_reached'] == 'True',
                 'baseline_predicts_reached': r['baseline_predicts_reached'] == 'True',
                 'query_maximin_w': float(r['query_maximin_w']),
                 'bottleneck_w': float(r['bottleneck_w']) if r['bottleneck_w'] else None,
                 'band': band_of_case[r['case']], 'reached': None}
                for r in previous.read_csv(output / 'predictions.csv')]
        episodes, astar_paths = [], {}
        for case in sorted(band_of_case):
            stage = case
            seed_folder, query = case.split('__')
            scenario = output / 'inputs' / seed_folder / f'{query}.yaml'
            record = json.loads((output / 'paths' / f'{case}.json').read_text(encoding='utf-8'))
            local, driven = drive_case(output, scenario, case)
            check_driven(case, record, local, driven)
            episodes += [{'case': case, **e} for e in local]
            astar_paths[case] = (next(r['map_id'] for r in rows if r['case'] == case),
                                 record['plans'][ASTAR]['poses'])
            for row in rows:
                if row['case'] == case and row['planning_status'] == 'success':
                    reached = sum(e['failure_class'] == 'reached' for e in local
                                  if e['planner'] == row['planner'])
                    row['reached'] = reached >= 2
        stage = 'decide'
        cluster_of = clusters(rows, astar_paths)
        decision = decide(rows, band_queries, cluster_of)
        decision['descriptive'] = describe(rows, episodes, band_of_case)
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
        print(json.dumps(Counter((r['planner'], r['planning_status']) for r in rows).most_common()))
    else:
        if not args.predictions_commit:
            parser.error('drive needs --predictions-commit')
        decision = drive(args.output_dir.resolve(), args.prereg_commit, args.predictions_commit)
        print(json.dumps({k: v for k, v in decision.items() if k != 'rule'}, indent=2,
                         allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
