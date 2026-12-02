"""Resolution-separation held-out of the frozen failure rule (steering S2).

Pre-registered in docs/RESOLUTION_RULE_HOLDOUT.md under research policy v2.  The maps come
from the step-2 generator (``results/leadin_holdout.py``: three families, obstacle edges on a
0.2 m lattice) and are rasterized at 0.1 m instead of 0.2 m, so the physical world is the
step-2 distribution and only the planning/collision grid resolution changes.  The phases,
replayed driving and integrity checks follow step 2 and step 3'.  Primary question: do
paths above the frozen threshold reach (precision >= 0.80)?  Secondary, registered
separately: among inflated A* paths, does zero footprint clearance go with lower reach?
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

from raceplan.common import OccupancyGrid

ROOT = Path(__file__).resolve().parents[1]


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


corridor = _load('_corridor_rule_holdout_for_resolution', 'results/corridor_rule_holdout.py')
step2 = corridor.step2
rule_dev, development, previous, identity, holdout = (step2.rule_dev, step2.development,
                                                      step2.previous, step2.identity, step2.holdout)

RESOLUTION = 0.1
POOL_SEEDS = tuple(range(2210, 3000))   # step-2 generator, scanned in order until quotas fill
STEP2_SCANNED = tuple(range(2108, 2186))
CORRIDOR_SEEDS = tuple(range(2186, 2210))
GENERATOR_CHECK_SEEDS = tuple(range(3006, 3012))   # planning only, never driven
SMOKE_SEEDS = (1990, 1991, 1992)        # this runner's tests only (1991 planned and driven)
PER_FAMILY = 8
SIMULATION_SEEDS = (71, 72, 73)
NOISE = step2.NOISE
TIMEOUT = step2.TIMEOUT
PLANNERS, SEEN, INFLATED, ASTAR = step2.PLANNERS, step2.SEEN, step2.INFLATED, step2.ASTAR
RULE_THRESHOLD = corridor.RULE_THRESHOLD
MIN_UPPER_UNITS = 8
MIN_UPPER_MAPS = 4
MIN_PRECISION = 0.80
MIN_GROUP_UNITS = 8
MIN_GROUP_MAPS = 4
MIN_FAMILY_GROUP_UNITS = 4
MIN_FOOTPRINT_GAP = 0.25
TOLERANCE = 1e-9
DECISION_RULE = (
    'Primary units: query x planner with a stored path not identical (x, y) to the raw A* path of '
    'the same query; label reached iff >= 2 of 3 seeds reached. Primary question: units of any '
    f'planner with bottleneck_w > {RULE_THRESHOLD} (rule.json root split); untested if fewer than '
    f'{MIN_UPPER_UNITS} units or {MIN_UPPER_MAPS} maps; confirmed iff the reached share >= '
    f'{MIN_PRECISION} (tolerance {TOLERANCE}); otherwise refuted. Secondary question (registered, '
    'reported separately, never replaces the primary): among astar_inflated primary units, the '
    'reached share of units with min_clearance_w > 0 minus that of units with min_clearance_w == 0; '
    f'untested if either group has fewer than {MIN_GROUP_UNITS} units or {MIN_GROUP_MAPS} maps; '
    f'confirmed iff the difference >= {MIN_FOOTPRINT_GAP} (tolerance {TOLERANCE}); otherwise '
    'refuted. A confirmed secondary counts as evidence for a follow-up rule only if at least one '
    f'family has both groups with >= {MIN_FAMILY_GROUP_UNITS} units and every such family shows a '
    'positive difference. A confirmed primary is read as holding for astar_inflated only when '
    f'astar_inflated alone has >= {MIN_UPPER_UNITS} threshold-clearing units and precision >= '
    f'{MIN_PRECISION}.'
)
INTERPRETATION = {
    'confirmed': 'registered criterion met on new step-2-generator maps rasterized at 0.1 m, pooled '
                 'and for inflated A* alone: the step-2 upper-side claim extends to this sample; no '
                 "attribution of the step-3' failure is made",
    'confirmed_mixed': 'the pooled precision clears 0.80 but inflated A* alone does not: the pass '
                       'comes from other planners, so resolution independence is not claimed',
    'confirmed_inflated_untested': 'the pooled precision clears 0.80 but inflated A* has fewer than '
                                   f'{MIN_UPPER_UNITS} threshold-clearing units: inflated A* alone is '
                                   'untested and resolution independence is not claimed',
    'refuted': 'registered criterion not met on new step-2-generator maps rasterized at 0.1 m: the '
               'step-2 upper-side claim is not shown at 0.1 m (resolution changes effective '
               'inflation clearance, path shape and wall-clock timeouts together; no attribution '
               'among them)',
    'untested': 'too few threshold-clearing paths',
    'secondary_confirmed': 'inflated A* paths whose footprint touches an obstacle reach clearly less '
                           'often than those with positive footprint clearance',
    'secondary_refuted': 'footprint contact does not separate inflated A* reach by the registered gap',
    'secondary_untested': 'too few inflated A* paths or maps in one footprint group',
}
FOLLOW_UP = {
    'confirmed': 'record; next direction needs a steering check and user approval',
    'refuted': 'record negative; next direction needs a steering check and user approval',
    'untested': 'record; no rerun with these seeds',
    'aborted': 'record only; no rerun with these seeds',
}
PREDICTION_FILES = step2.PREDICTION_FILES
COMMITTED = ROOT / 'results/analysis/resolution_rule_holdout_20261202/predict'


# ---------------------------------------------------------------- maps
def fine_grid(rectangles) -> OccupancyGrid:
    """The step-2 rectangles rasterized at 0.1 m (same physical obstacles)."""
    if corridor.RESOLUTION != RESOLUTION:
        raise ValueError('the borrowed rasterizer no longer works at this runner resolution')
    return OccupancyGrid(corridor.rasterize(rectangles), RESOLUTION)


def inventory():
    """0.2 m inventory for novelty: step 2's inventory plus every map step 2 scanned."""
    grids, queries = step2.inventory()
    for seed in STEP2_SCANNED + GENERATOR_CHECK_SEEDS + SMOKE_SEEDS:
        _, grid, pairs, _ = holdout.generate(seed)
        grids[f'generated seed {seed}'] = grid
        queries |= {identity.query_fingerprint_v2(grid, *pair) for pair in pairs if pair is not None}
    return grids, queries


def write_inputs(folder: Path, pool):
    scenarios, unavailable = [], []
    for seed, (family, _, pairs, rectangles) in sorted(pool.items()):
        grid = fine_grid(rectangles)
        member = folder / f'seed{seed}_{family}'
        member.mkdir(parents=True)
        image = np.flipud(np.where(grid.occupied, 0, 255)).astype('uint8')
        Image.fromarray(image).save(member / 'map.pgm')
        (member / 'map.yaml').write_text(yaml.safe_dump({
            'image': 'map.pgm', 'resolution': RESOLUTION, 'origin': [0.0, 0.0, 0.0],
            'license': 'CC0-1.0',
            'source': f'RacePlan step-2 generator seed {seed} rasterized at 0.1 m'}), encoding='utf-8')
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


def check_pool(pool, per_family):
    """Every family filled and every kept map's 0.1 m raster equals its 0.2 m raster."""
    counts = Counter(family for family, *_ in pool.values())
    if any(counts[f] != per_family for f in development.FAMILIES):
        raise ValueError(f'family quota not met: {dict(counts)}')
    for seed, (_, coarse, _, rectangles) in pool.items():
        if abs(coarse.resolution - 2 * RESOLUTION) > 1e-12:
            raise ValueError(f'seed {seed}: the generator map is not on the 0.2 m lattice')
        blocks = fine_grid(rectangles).occupied.reshape(coarse.height, 2, coarse.width, 2)
        if not (np.array_equal(blocks.all(axis=(1, 3)), coarse.occupied)
                and np.array_equal(blocks.any(axis=(1, 3)), coarse.occupied)):
            raise ValueError(f'seed {seed}: 0.1 m raster differs from the 0.2 m map')


def source_files():
    return corridor.source_files() + [Path(__file__).resolve(), ROOT / 'results/corridor_rule_holdout.py']


# ---------------------------------------------------------------- predict
def predict(output: Path, prereg_commit: str, pool_seeds=POOL_SEEDS, per_family=PER_FAMILY):
    if output.exists():
        raise ValueError('output directory already exists')
    if COMMITTED.exists():
        raise ValueError('predictions were already committed; the predict phase runs once')
    exposed = set(step2.EARLIER_HOLDOUT_SEEDS + STEP2_SCANNED + CORRIDOR_SEEDS + GENERATOR_CHECK_SEEDS
                  + corridor.GENERATOR_DEV_SEEDS)
    if set(pool_seeds) & exposed:
        raise ValueError('pool overlaps exposed or generator-check seeds')
    state = previous.repository_state(prereg_commit)
    if state['run_commit'] != state['prereg_commit']:
        raise ValueError('predict runs at the pre-registration commit itself')
    tree, baseline = step2.frozen_rule(), step2.frozen_baseline()
    output.mkdir(parents=True)
    started = perf_counter()
    previous.write_json(output / 'run_start.json', {**state, 'phase': 'predict'})
    stage = 'pool'
    try:
        pool, report, skipped, last = holdout.build_pool(pool_seeds, inventory(), per_family)
        check_pool(pool, per_family)
        previous.write_json(output / 'novelty.json', {
            'members': report, 'skipped_near_or_exact_duplicates': skipped,
            'near_duplicate_iou': development.NEAR_DUPLICATE_IOU, 'per_family': per_family,
            'scanned_seeds': [min(pool_seeds), last], 'compared_at': '0.2 m (generator raster)'})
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
            'kind': 'resolution_held_out_prediction_phase', 'policy': 'research policy v2; steering S2',
            **state, 'uv_lock_sha256': previous.digest(ROOT / 'uv.lock'),
            'python': sys.version.split()[0], 'platform': platform.platform(),
            'scanned_seeds_consumed': [min(pool_seeds), last], 'pool_kept': sorted(pool),
            'unavailable_queries': unavailable, 'queries': len(scenarios), 'resolution_m': RESOLUTION,
            'planners': list(PLANNERS), 'timeout_s': TIMEOUT, 'rule_sha256': step2.RULE_SHA256,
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


def decide(rows, family_of_case):
    labelled = [r for r in rows if r['primary'] and r['reached'] is not None]
    upper = [r for r in labelled if r['bottleneck_w'] > RULE_THRESHOLD]
    upper_maps = {r['map_id'] for r in upper}
    precision = float(np.mean([r['reached'] for r in upper])) if upper else None
    if len(upper) < MIN_UPPER_UNITS or len(upper_maps) < MIN_UPPER_MAPS:
        verdict = 'untested'
    elif precision >= MIN_PRECISION - TOLERANCE:
        verdict = 'confirmed'
    else:
        verdict = 'refuted'
    upper_inflated = [r for r in upper if r['planner'] == INFLATED]
    inflated_precision = (float(np.mean([r['reached'] for r in upper_inflated]))
                          if upper_inflated else None)
    interpretation = INTERPRETATION[verdict]
    if verdict == 'confirmed' and len(upper_inflated) < MIN_UPPER_UNITS:
        interpretation = INTERPRETATION['confirmed_inflated_untested']
    elif verdict == 'confirmed' and inflated_precision < MIN_PRECISION - TOLERANCE:
        interpretation = INTERPRETATION['confirmed_mixed']

    inflated = [r for r in labelled if r['planner'] == INFLATED]
    zero = [r for r in inflated if r['min_clearance_w'] <= 0.0]
    positive = [r for r in inflated if r['min_clearance_w'] > 0.0]

    def share(units):
        return float(np.mean([r['reached'] for r in units])) if units else None

    if (len(zero) < MIN_GROUP_UNITS or len(positive) < MIN_GROUP_UNITS
            or len({r['map_id'] for r in zero}) < MIN_GROUP_MAPS
            or len({r['map_id'] for r in positive}) < MIN_GROUP_MAPS):
        secondary, gap = 'untested', None
    else:
        gap = share(positive) - share(zero)
        secondary = 'confirmed' if gap >= MIN_FOOTPRINT_GAP - TOLERANCE else 'refuted'
    by_family = {}
    for family in sorted({family_of_case[r['case']] for r in inflated}):
        z = [r for r in zero if family_of_case[r['case']] == family]
        p = [r for r in positive if family_of_case[r['case']] == family]
        by_family[family] = {'zero_units': len(z), 'zero_reached': sum(r['reached'] for r in z),
                             'positive_units': len(p), 'positive_reached': sum(r['reached'] for r in p)}
    eligible = [f for f, v in by_family.items()
                if v['zero_units'] >= MIN_FAMILY_GROUP_UNITS and v['positive_units'] >= MIN_FAMILY_GROUP_UNITS]
    consistent = bool(eligible) and all(
        by_family[f]['positive_reached'] / by_family[f]['positive_units']
        > by_family[f]['zero_reached'] / by_family[f]['zero_units'] for f in eligible)

    seen = [r for r in labelled if r['planner'] in SEEN]
    y = np.array([r['reached'] for r in seen], bool)

    def ba(predicted):
        return (rule_dev._finite(rule_dev.balanced_accuracy(y, np.array(predicted, bool)))
                if y.any() and not y.all() else None)

    lower = [r for r in seen if r['bottleneck_w'] >= corridor.OVERLAP_THRESHOLD
             and not r['rule_predicts_reached']]
    return {'rule': DECISION_RULE,
            'verdict': verdict, 'interpretation': interpretation,
            'follow_up': FOLLOW_UP[verdict],
            'upper': {'units': len(upper), 'maps': len(upper_maps), 'precision_reached': precision,
                      'inflated_only': {'units': len(upper_inflated),
                                        'precision_reached': inflated_precision},
                      'by_planner': {p: {'units': sum(r['planner'] == p for r in upper),
                                         'reached': sum(r['reached'] for r in upper if r['planner'] == p)}
                                     for p in sorted({r['planner'] for r in upper})},
                      'per_map_reached': {m: [r['reached'] for r in upper if r['map_id'] == m]
                                          for m in sorted(upper_maps)}},
            'secondary_footprint': {'verdict': secondary,
                                    'interpretation': INTERPRETATION[f'secondary_{secondary}'],
                                    'zero_units': len(zero), 'zero_reached_share': share(zero),
                                    'zero_maps': len({r['map_id'] for r in zero}),
                                    'positive_units': len(positive),
                                    'positive_reached_share': share(positive),
                                    'positive_maps': len({r['map_id'] for r in positive}), 'gap': gap,
                                    'by_family': by_family, 'eligible_families': eligible,
                                    'family_consistent': consistent,
                                    'evidence_for_follow_up': secondary == 'confirmed' and consistent},
            'descriptive': {
                'lower_side_seen': {'units': len(lower), 'failed': sum(not r['reached'] for r in lower)},
                'seen_balanced_accuracy': {
                    'units': len(seen), 'rule': ba([r['rule_predicts_reached'] for r in seen]),
                    'planner_name': ba([r['baseline_predicts_reached'] for r in seen]),
                    'no_overlap': ba([r['bottleneck_w'] >= corridor.OVERLAP_THRESHOLD for r in seen])},
                'per_planner': {p: {'planned': sum(r['planner'] == p and r['planning_status'] == 'success'
                                                   for r in rows),
                                    'queries': sum(r['planner'] == p for r in rows),
                                    'reached': sum(bool(r['reached']) for r in rows if r['planner'] == p)}
                                for p in PLANNERS},
                'excluded_planning_failures': dict(Counter(r['planner'] for r in rows
                                                           if r['planning_status'] != 'success'))}}


def drive(output: Path, prereg_commit: str, predictions_commit: str, committed: Path = COMMITTED):
    state = previous.repository_state(predictions_commit)
    prereg = previous.git('rev-parse', '--verify', f'{prereg_commit}^{{commit}}')
    if previous.subprocess.run(['git', 'merge-base', '--is-ancestor', prereg,
                                state['prereg_commit']], cwd=ROOT).returncode:
        raise ValueError('pre-registration commit is not an ancestor of the predictions commit')
    if any((output / name).exists() for name in ('decision.json', 'drive_start.json', 'aborted.json')):
        raise ValueError('this output was already driven or aborted')
    started = perf_counter()
    try:
        protocol = verify_committed_predictions(output, committed, state['prereg_commit'], prereg)
    except BaseException as exc:
        previous.write_json(output / 'aborted.json', {
            'phase': 'drive', 'stage': 'verify', 'error': repr(exc),
            'follow_up': FOLLOW_UP['aborted'], 'wall_time_s': perf_counter() - started})
        raise
    previous.write_json(output / 'drive_start.json', {**state, 'prereg_commit': prereg,
                                                      'predictions_commit': state['prereg_commit'],
                                                      'phase': 'drive'})
    stage = 'drive'
    try:
        queries = previous.read_csv(output / 'queries.csv')
        rows = [{**r, 'primary': r['primary'] == 'True',
                 'rule_predicts_reached': r['rule_predicts_reached'] == 'True',
                 'baseline_predicts_reached': r['baseline_predicts_reached'] == 'True',
                 'bottleneck_w': float(r['bottleneck_w']) if r['bottleneck_w'] else None,
                 'min_clearance_w': float(r['min_clearance_w']) if r['min_clearance_w'] else None,
                 'reached': None}
                for r in previous.read_csv(output / 'predictions.csv')]
        episodes = []
        for case in [q['case'] for q in queries]:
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
        decision = decide(rows, {q['case']: q['family'] for q in queries})
        phases = Counter()
        for episode in episodes:
            phase = rule_dev.collision_phase(episode)
            if phase:
                phases[f"{episode['planner']}/{phase}"] += 1
        decision['descriptive']['collision_phase_counts'] = dict(sorted(phases.items()))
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
