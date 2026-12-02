"""Failure-rule runner: features, unit collection, tree, leave-one-map-out, verdict.

Synthetic maps, paths and episode tables only; the exposed development runs the
rule is fitted on are never read here.
"""
import importlib.util
import json
from math import atan2, pi
from pathlib import Path

import numpy as np
import pytest

from raceplan.common import OccupancyGrid, Pose2D

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("failure_rule", ROOT / "results/failure_rule_development.py")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)
SEEDS = (11, 12, 13)


def straight(x0, x1, y, step=0.1):
    return [Pose2D(x, y, 0.0) for x in np.arange(x0, x1 + 1e-9, step)]


def open_grid():
    return OccupancyGrid(np.zeros((100, 100), dtype=bool), 0.1)


# ---------------------------------------------------------------- features
def test_straight_path_in_open_map_is_benign_and_vehicle_normalized():
    f = runner.path_features(straight(2.0, 6.0, 5.0), open_grid(), Pose2D(2.0, 5.0, 0.0))
    assert f['curvature_ratio'] == pytest.approx(0.0, abs=1e-9)
    assert f['start_offset_ld'] == pytest.approx(0.0) and f['heading_mismatch_rad'] == pytest.approx(0.0)
    assert f['first_corner_ld'] == pytest.approx(4.0 / runner.LOOKAHEAD_M)
    assert f['detour'] == pytest.approx(1.0, abs=1e-6)
    assert f['min_clearance_w'] > 5 and f['bottleneck_w'] > 5


def test_first_corner_offset_heading_and_start_clearance():
    occupied = np.zeros((100, 100), dtype=bool)
    occupied[54:56, 20:30] = True  # wall just left of the first 1 m only
    grid = OccupancyGrid(occupied, 0.1)
    corner = [Pose2D(2.0, 5.0, 0.0), Pose2D(4.0, 5.0, 0.0), Pose2D(4.0, 8.0, pi / 2)]
    f = runner.path_features(corner, grid, Pose2D(1.8, 5.0, 0.4))
    assert f['first_corner_ld'] == pytest.approx(2.0 / runner.LOOKAHEAD_M, abs=0.1 / runner.LOOKAHEAD_M)
    assert f['start_offset_ld'] == pytest.approx(0.2 / runner.LOOKAHEAD_M)
    assert f['heading_mismatch_rad'] == pytest.approx(0.4, abs=1e-9)
    assert f['curvature_ratio'] > 1  # a sharp polyline corner exceeds the steering limit
    assert f['start_clearance_w'] == pytest.approx(f['min_clearance_w'])
    assert f['start_clearance_w'] < 1.0
    # arc length of the stored polyline, not the corner-cutting resampled chords
    assert f['detour'] == pytest.approx(5.0 / np.hypot(2.2, 3.0))


def test_heading_is_read_at_0_3_m_of_arc_on_the_stored_path():
    # first segment 0.2 m east, then north: the point at 0.3 m arc is (2.2, 5.1)
    path = [Pose2D(2.0, 5.0, 0.0), Pose2D(2.2, 5.0, 0.0), Pose2D(2.2, 7.0, pi / 2)]
    f = runner.path_features(path, open_grid(), Pose2D(2.0, 5.0, 0.0))
    assert f['heading_mismatch_rad'] == pytest.approx(atan2(0.1, 0.2))


def test_degenerate_paths_follow_registered_conventions():
    start = Pose2D(5.0, 5.0, 1.0)
    stationary = runner.path_features([Pose2D(5.0, 5.0, 0.0)] * 3, open_grid(), start)
    assert stationary['curvature_ratio'] == 0 and stationary['first_corner_ld'] == 0
    assert stationary['heading_mismatch_rad'] == 0 and stationary['detour'] == 1.0
    loop = [Pose2D(5.0, 5.0, 0.0), Pose2D(6.0, 5.0, 0.0), Pose2D(5.0, 5.0, pi)]
    returning = runner.path_features(loop, open_grid(), start)
    assert returning['detour'] == pytest.approx(2.0 / runner.VERIFY_SPACING_M)
    two = runner.path_features([Pose2D(5.0, 5.0, 0.0), Pose2D(5.05, 5.0, 0.0)], open_grid(),
                               Pose2D(5.0, 5.0, 0.0))
    assert all(np.isfinite(v) for v in two.values())
    # forward 0.125 m and back: the 0.3 m heading point is the start, so the first segment is used
    back = [Pose2D(5.0, 5.0, 0.0), Pose2D(5.0, 5.125, 0.0), Pose2D(5.0, 5.0, 0.0)]
    assert runner.path_features(back, open_grid(), Pose2D(5.0, 5.0, 0.0))['heading_mismatch_rad'] == \
        pytest.approx(pi / 2)


def test_stationary_footprint_uses_the_start_yaw():
    occupied = np.zeros((100, 100), dtype=bool)
    occupied[56:, :] = True  # wall from y = 5.6 m
    grid = OccupancyGrid(occupied, 0.1)
    still = [Pose2D(5.0, 5.0, 0.0)]
    along = runner.path_features(still, grid, Pose2D(5.0, 5.0, 0.0))['min_clearance_w']
    toward = runner.path_features(still, grid, Pose2D(5.0, 5.0, pi / 2))['min_clearance_w']
    assert toward < along


def test_polyline_not_divisible_by_the_sample_spacing():
    path = [Pose2D(2.0, 5.0, 0.0), Pose2D(4.03, 5.0, 0.0), Pose2D(4.03, 7.0, pi / 2)]
    f = runner.path_features(path, open_grid(), Pose2D(2.0, 5.0, 0.0))
    assert f['first_corner_ld'] * runner.LOOKAHEAD_M == pytest.approx(2.03, abs=0.1)
    assert f['detour'] == pytest.approx(4.03 / np.hypot(2.03, 2.0))


# ---------------------------------------------------------------- learning
def test_tree_recovers_threshold_and_respects_depth_and_leaf_size():
    x = np.linspace(0, 1, 40)[:, None]
    y = x[:, 0] > 0.6
    tree = runner.fit_tree(x, y)
    assert 0.55 < tree['threshold'] < 0.65
    assert runner.balanced_accuracy(y, runner.predict_tree(tree, x)) == 1.0
    noisy = np.random.default_rng(0).random((60, 3))
    labels = np.random.default_rng(1).random(60) > 0.5
    deep = runner.fit_tree(noisy, labels)

    def depth(node):
        return 0 if 'leaf' in node else 1 + max(depth(node['left']), depth(node['right']))

    def leaves(node):
        return [node['n']] if 'leaf' in node else leaves(node['left']) + leaves(node['right'])

    assert depth(deep) <= runner.MAX_DEPTH and min(leaves(deep)) >= runner.MIN_LEAF


def test_tree_leaves_use_class_weights_not_counts():
    # One feature value for everything: the root is a leaf holding 6 reached and 24 failed.
    # Unweighted majority would say "failed"; with balanced weights the tie goes to reached.
    x = np.zeros((30, 1))
    y = np.arange(30) < 6
    assert runner.fit_tree(x, y)['leaf'] is True
    # 5 reached vs 25 failed in a leaf after a split: weighted 5/10 vs 25/40 -> failed;
    # 5 reached vs 7 failed -> reached (unweighted would say failed).
    x = np.r_[np.zeros(12), np.ones(28)][:, None]
    y = np.r_[[True] * 5 + [False] * 7, [True] * 5 + [False] * 23]
    tree = runner.fit_tree(x, y)
    assert runner.predict_tree(tree, [[0.0]])[0] and not runner.predict_tree(tree, [[1.0]])[0]


def test_equal_gain_keeps_the_first_feature():
    x = np.repeat(np.linspace(0, 1, 20)[:, None], 2, axis=1)
    y = x[:, 0] > 0.5
    assert runner.fit_tree(x, y)['feature'] == 0


def test_leave_one_map_out_never_trains_on_the_held_map():
    # Each map's label is a coincidence of a feature value only that map has.
    x = np.repeat(np.arange(10, dtype=float), 6)[:, None]
    y = np.repeat(np.arange(10) % 2 == 0, 6)
    maps = np.repeat([f'm{i}' for i in range(10)], 6)
    planners = np.array(['a'] * len(y))
    tree_pred, base_pred, aux_pred = runner.leave_one_map_out(x, y, planners, maps)
    assert runner.balanced_accuracy(y, tree_pred) < 0.75
    # Without the held map the training balance tips to the opposite label (unweighted),
    # or to an exact tie that predicts reached (balanced, one planner).
    assert runner.balanced_accuracy(y, aux_pred) == 0.0
    assert runner.balanced_accuracy(y, base_pred) == 0.5


def test_planner_baseline_is_class_balanced():
    # overall training reach rate 4/10; planner b reaches 2/5 (= overall) -> tie -> reached,
    # c reaches 1/4 (< overall) -> failed. Unweighted majority would call b failed.
    planners = ['a'] + ['b'] * 5 + ['c'] * 4
    labels = [True] + [True, True, False, False, False] + [True, False, False, False]
    pred = runner.planner_baseline(planners, labels, ['a', 'b', 'c', 'unseen'])
    assert list(pred) == [True, True, False, True]
    assert list(runner.planner_majority(planners, labels, ['b'])) == [False]
    assert list(runner.planner_baseline(['a', 'b'], [False, False], ['a', 'z'])) == [False, False]


@pytest.mark.parametrize('tree_hits, base_hits, verdict, unmet', [
    (18, 12, 'selected', []),                          # 0.90 vs 0.60
    (18, 17, 'none', ['margin over baseline >= 0.1']),  # margin 0.05
    (14, 6, 'none', ['tree balanced accuracy >= 0.75']),  # 0.70, margin 0.40
])
def test_decide_thresholds(tree_hits, base_hits, verdict, unmet):
    y = np.array([True] * 10 + [False] * 10)

    def hits(n):  # n correct predictions split evenly over both classes
        pred = ~y.copy()
        pred[:n // 2] = y[:n // 2]
        pred[10:10 + n - n // 2] = y[10:10 + n - n // 2]
        return pred

    decision = runner.decide(y, hits(tree_hits), hits(base_hits))
    assert decision['verdict'] == verdict and decision['unmet_conditions'] == unmet
    assert decision['follow_up'] == runner.FOLLOW_UP[verdict]


def test_decide_is_undecidable_with_few_failures_or_no_units():
    y = np.array([True] * 20 + [False] * (runner.MIN_CLASS_UNITS - 1))
    assert runner.decide(y, y, y)['verdict'] == 'undecidable'
    empty = runner.decide(np.array([], bool), np.array([], bool), np.array([], bool))
    assert empty['verdict'] == 'undecidable' and empty['lomo_tree_balanced_accuracy'] is None


def test_decide_boundary_uses_tolerance():
    # 0.85 - 0.75 is 0.09999999999999998 in floating point; it must count as the margin.
    y = np.array([True] * 20 + [False] * 20)
    tree = y.copy()
    tree[:6] = False       # TPR 0.70, TNR 1.0 -> BA 0.85
    base = y.copy()
    base[:10] = False      # TPR 0.50, TNR 1.0 -> BA 0.75
    decision = runner.decide(y, tree, base)
    assert decision['margin'] < 0.10 and decision['verdict'] == 'selected'


def test_collision_phase():
    row = {'failure_class': 'driving_collision', 'completion_time_s': '2.5', 'goal_distance_m': '5'}
    assert runner.collision_phase(row) == 'start'
    assert runner.collision_phase(row | {'completion_time_s': '9'}) == 'middle'
    assert runner.collision_phase(row | {'completion_time_s': '9', 'goal_distance_m': '0.5'}) == 'goal_approach'
    assert runner.collision_phase({'failure_class': 'initial_collision'}) == ''


# ---------------------------------------------------------------- inputs and run
def write_source(folder: Path, cases, outcomes, seeds=SEEDS, manifest_seeds=None, registered=None):
    """cases: {case: (occupied, {planner: [(x, y), ...]})}; outcomes: {(case, planner): [class]*3}.

    A planner listed in outcomes but absent from the case's paths failed to plan.
    """
    from PIL import Image
    rows = ['case,planner,simulation_seed,planning_status,failure_class,completion_time_s,goal_distance_m']
    for case, (occupied, paths) in cases.items():
        batch = folder / 'batches' / case
        inputs = folder / 'inputs' / case
        batch.mkdir(parents=True)
        inputs.mkdir(parents=True)
        Image.fromarray(np.where(np.flipud(occupied), 0, 254).astype(np.uint8)).save(inputs / 'map.pgm')
        (inputs / 'map.yaml').write_text(
            'image: map.pgm\nresolution: 0.1\norigin: [0.0, 0.0, 0.0]\n'
            'source: synthetic test map\nlicense: CC0-1.0\n', encoding='utf-8')
        planners = sorted({p for c, p in outcomes if c == case})
        listed = registered if registered is not None else planners
        (batch / 'comparison_manifest.json').write_text(json.dumps({
            'scenario': {'map_path': str(inputs / 'map.yaml'),
                         'start': {'x': 1.0, 'y': 1.0, 'yaw': 0.0}},
            'map_image': str(inputs / 'map.pgm'),
            'simulation_seeds': list(manifest_seeds or seeds),
            'planners': {p: {} for p in listed},
            'map_yaml_sha256': runner.previous.digest(inputs / 'map.yaml'),
            'map_image_sha256': runner.previous.digest(inputs / 'map.pgm')}), encoding='utf-8')
        lines = ['plan_id,waypoint,x_m,y_m,yaw_rad']
        for planner, poses in paths.items():
            lines += [f'{planner},{i},{x},{y},0.0' for i, (x, y) in enumerate(poses)]
        (batch / 'comparison_paths.csv').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        for planner in planners:
            status = 'success' if planner in paths else 'failure'
            rows += [f'{case},{planner},{seed},{status},{c},1.0,3.0'
                     for seed, c in zip(seeds, outcomes[case, planner])]
    (folder / 'episodes.csv').write_text('\n'.join(rows) + '\n', encoding='utf-8')
    all_planners = tuple(sorted({p for _, p in outcomes}))
    return {str(folder): (len(cases), registered if registered is not None else all_planners, SEEDS)}


def open_map(size=40):
    return np.zeros((size, size), dtype=bool)


def test_collect_units_keeps_every_query_planner_and_counts_planning_failures(tmp_path):
    same = [(1.0, 1.0), (2.0, 1.0)]
    sources = write_source(tmp_path / 's', {'case0': (open_map(), {
        'astar': [(1.0, 1.0), (1.0, 2.0)], 'smoothed_low_clearance': same, 'leadin_rescue_k3': same})},
        {('case0', 'astar'): ['reached'] * 2 + ['driving_collision'],
         ('case0', 'smoothed_low_clearance'): ['reached'] * 3,
         ('case0', 'leadin_rescue_k3'): ['driving_collision'] * 3,
         ('case0', 'hybrid_astar'): ['planning_failure'] * 3})
    units, inputs, excluded = runner.collect_units(sources)
    assert {u['planner']: u['reached'] for u in units} == {
        'astar': True, 'smoothed_low_clearance': True, 'leadin_rescue_k3': False}
    assert excluded == {'hybrid_astar': 1}
    assert len(inputs) == 5 and all(len(v) == 64 for v in inputs.values())
    groups = runner.identical_path_groups(units)
    assert groups['distinct_paths'] == 2 and groups['shared_groups'] == 1
    assert groups['label_disagreements'] == [
        f'{tmp_path / "s"}/case0:leadin_rescue_k3;smoothed_low_clearance']


def one_case(tmp_path, name='s', **kwargs):
    return write_source(tmp_path / name, {'case0': (open_map(), {'astar': [(1.0, 1.0), (2.0, 1.0)]})},
                        {('case0', 'astar'): ['reached'] * 3}, **kwargs)


def test_collect_units_refuses_inconsistent_inputs(tmp_path):
    sources = one_case(tmp_path, 'yaml')
    (tmp_path / 'yaml/inputs/case0/map.yaml').write_text(
        'image: map.pgm\nresolution: 0.2\norigin: [0.0, 0.0, 0.0]\nsource: s\nlicense: CC0-1.0\n',
        encoding='utf-8')
    with pytest.raises(ValueError, match='map_yaml_sha256'):
        runner.collect_units(sources)

    # yaml now points at another image than the one the manifest hashed
    sources = one_case(tmp_path, 'image')
    from PIL import Image
    other = open_map()
    other[0, 0] = True
    Image.fromarray(np.where(np.flipud(other), 0, 254).astype(np.uint8)).save(
        tmp_path / 'image/inputs/case0/other.pgm')
    manifest_path = tmp_path / 'image/batches/case0/comparison_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    yaml_path = tmp_path / 'image/inputs/case0/map.yaml'
    yaml_path.write_text(yaml_path.read_text(encoding='utf-8').replace('map.pgm', 'other.pgm'),
                         encoding='utf-8')
    manifest['map_yaml_sha256'] = runner.previous.digest(yaml_path)
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(ValueError, match='map_image_sha256'):
        runner.collect_units(sources)

    with pytest.raises(ValueError, match='seeds'):
        runner.collect_units(one_case(tmp_path, 'dup', seeds=(11, 11, 13)))
    # manifest and episodes agree with each other but not with the registration
    with pytest.raises(ValueError, match='registration'):
        runner.collect_units(one_case(tmp_path, 'dup2', seeds=(11, 11, 13), manifest_seeds=(11, 11, 13)))
    sources = one_case(tmp_path, 'missing')
    with pytest.raises(ValueError, match='registration'):
        runner.collect_units({k: (n, ('astar', 'hybrid_astar'), s) for k, (n, _, s) in sources.items()})
    with pytest.raises(ValueError, match='registered'):
        runner.collect_units({k: (2, *v[1:]) for k, v in one_case(tmp_path, 'count').items()})

    sources = one_case(tmp_path, 'status')
    episodes = tmp_path / 'status/episodes.csv'
    episodes.write_text(episodes.read_text(encoding='utf-8').replace('success', 'failure', 1),
                        encoding='utf-8')
    with pytest.raises(ValueError, match='planning status'):
        runner.collect_units(sources)


def no_git(monkeypatch):
    monkeypatch.setattr(runner.previous, 'repository_state',
                        lambda commit: {'run_commit': 'x', 'tracked_tree_dirty': False,
                                        'prereg_commit': commit})


def test_run_end_to_end_on_synthetic_source(tmp_path, monkeypatch):
    no_git(monkeypatch)
    cases, outcomes = {}, {}
    for index in range(6):
        occupied = open_map()
        occupied[12:14, 15:25] = index % 2 == 0  # wall beside the path on even maps
        occupied[35, 30 + index] = True  # distinct map image per case
        cases[f'case{index}'] = (occupied, {
            'astar': [(1.0, 1.0), (2.0, 1.1), (3.0, 1.0)],
            'hybrid_astar': [(1.0, 1.0), (2.0, 1.0), (3.0, 1.0)]})
        for planner in ('astar', 'hybrid_astar'):
            outcomes[f'case{index}', planner] = (['driving_collision'] * 3 if index % 2 == 0
                                                 else ['reached'] * 3)
    sources = write_source(tmp_path / 's', cases, outcomes)
    output = tmp_path / 'out'
    decision = runner.run(output, 'prereg', sources=sources)
    assert decision['verdict'] == 'undecidable' and decision['units'] == 12 and decision['maps'] == 6
    assert set(decision['per_planner']) == {'astar', 'hybrid_astar'}
    assert {p.name for p in output.iterdir()} == {
        'run_start.json', 'protocol_start.json', 'features.csv', 'rule.json', 'protocol.json',
        'decision.json'}
    with pytest.raises(ValueError, match='exists'):
        runner.run(output, 'prereg', sources=sources)


def test_run_with_no_units_is_undecidable_and_writes_header(tmp_path, monkeypatch):
    no_git(monkeypatch)
    sources = write_source(tmp_path / 's', {'case0': (open_map(), {})},
                           {('case0', 'astar'): ['planning_failure'] * 3})
    decision = runner.run(tmp_path / 'out', 'prereg', sources=sources)
    assert decision['verdict'] == 'undecidable' and decision['final_tree'] is None
    header = (tmp_path / 'out/features.csv').read_text(encoding='utf-8').splitlines()
    assert header == [','.join(runner.FEATURE_COLUMNS)]


def test_aborted_run_records_commits(tmp_path, monkeypatch):
    no_git(monkeypatch)
    with pytest.raises(FileNotFoundError):
        runner.run(tmp_path / 'out', 'prereg', sources={str(tmp_path / 'missing'): (1, ('astar',), SEEDS)})
    aborted = json.loads((tmp_path / 'out/aborted.json').read_text(encoding='utf-8'))
    assert aborted['prereg_commit'] == 'prereg' and aborted['stage'] == 'collect'
