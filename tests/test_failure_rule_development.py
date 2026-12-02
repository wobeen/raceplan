"""Failure-rule runner: features, unit collection, tree, leave-one-map-out, verdict.

Synthetic maps, paths and episode tables only; the exposed development runs the
rule is fitted on are never read here.
"""
import importlib.util
import json
from math import pi
from pathlib import Path

import numpy as np
import pytest

from raceplan.common import OccupancyGrid, Pose2D

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("failure_rule", ROOT / "results/failure_rule_development.py")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def straight(x0, x1, y, step=0.1):
    return [Pose2D(x, y, 0.0) for x in np.arange(x0, x1 + 1e-9, step)]


def test_straight_path_in_open_map_is_benign_and_vehicle_normalized():
    grid = OccupancyGrid(np.zeros((100, 100), dtype=bool), 0.1)
    f = runner.path_features(straight(2.0, 6.0, 5.0), grid, Pose2D(2.0, 5.0, 0.0))
    assert f['curvature_ratio'] == pytest.approx(0.0, abs=1e-9)
    assert f['start_offset_ld'] == pytest.approx(0.0) and f['heading_mismatch_rad'] == pytest.approx(0.0)
    assert f['first_corner_ld'] == pytest.approx(4.0 / runner.LOOKAHEAD_M, abs=0.15)
    assert f['detour'] == pytest.approx(1.0, abs=1e-6)
    assert f['min_clearance_w'] > 5 and f['bottleneck_w'] > 5


def test_first_corner_offset_heading_and_start_clearance():
    occupied = np.zeros((100, 100), dtype=bool)
    occupied[54:56, 20:30] = True  # wall just left of the first 1 m only
    grid = OccupancyGrid(occupied, 0.1)
    corner = straight(2.0, 4.0, 5.0) + [Pose2D(4.0, y, pi / 2) for y in np.arange(5.1, 8.0, 0.1)]
    start = Pose2D(1.8, 5.0, 0.4)
    f = runner.path_features(corner, grid, start)
    assert f['first_corner_ld'] == pytest.approx(2.0 / runner.LOOKAHEAD_M, abs=0.2)
    assert f['start_offset_ld'] == pytest.approx(0.2 / runner.LOOKAHEAD_M)
    assert f['heading_mismatch_rad'] == pytest.approx(0.4, abs=1e-6)
    assert f['curvature_ratio'] > 1  # a sharp polyline corner exceeds the steering limit
    assert f['start_clearance_w'] == pytest.approx(f['min_clearance_w'])
    assert f['start_clearance_w'] < 1.0
    assert f['detour'] == pytest.approx((2.0 + 2.9) / np.hypot(2.2, 2.9), rel=0.03)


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


def test_tree_is_class_balanced():
    x = np.arange(30, dtype=float)[:, None]
    y = x[:, 0] >= 24  # 6 positives, 24 negatives
    tree = runner.fit_tree(x, y)
    assert runner.predict_tree(tree, [[29.0]])[0] and not runner.predict_tree(tree, [[0.0]])[0]


def test_leave_one_map_out_never_trains_on_the_held_map():
    # Each map's label is a map-specific coincidence of a feature value that only that
    # map has; memorizing would need the held map in training.
    x = np.repeat(np.arange(10, dtype=float), 6)[:, None]
    y = np.repeat(np.arange(10) % 2 == 0, 6)
    maps = np.repeat([f'm{i}' for i in range(10)], 6)
    planners = np.array(['a'] * len(y))
    tree_pred, base_pred = runner.leave_one_map_out(x, y, planners, maps)
    assert runner.balanced_accuracy(y, tree_pred) < 0.75
    # Without the held map the training majority is always the opposite label.
    assert runner.balanced_accuracy(y, base_pred) == 0.0


def test_planner_baseline_uses_training_majority():
    pred = runner.planner_baseline(['a', 'a', 'b', 'b', 'b'], [True, True, False, False, True],
                                   ['a', 'b', 'c'])
    assert list(pred) == [True, False, True]


@pytest.mark.parametrize('tree_hits, base_hits, verdict', [
    (18, 12, 'selected'),   # 0.90 vs 0.60
    (18, 17, 'none'),       # margin 0.05
    (14, 6, 'none'),        # 0.70 < 0.75
])
def test_decide_thresholds(tree_hits, base_hits, verdict):
    y = np.array([True] * 10 + [False] * 10)

    def hits(n):  # n correct predictions split evenly over both classes
        pred = ~y.copy()
        pred[:n // 2] = y[:n // 2]
        pred[10:10 + n - n // 2] = y[10:10 + n - n // 2]
        return pred

    decision = runner.decide(y, hits(tree_hits), hits(base_hits))
    assert decision['verdict'] == verdict
    assert decision['follow_up'] == runner.FOLLOW_UP[verdict]


def test_decide_is_undecidable_with_few_failures():
    y = np.array([True] * 20 + [False] * (runner.MIN_CLASS_UNITS - 1))
    assert runner.decide(y, y, y)['verdict'] == 'undecidable'

def test_decide_boundary_uses_tolerance():
    # 0.85 - 0.75 is 0.09999999999999998 in floating point; it must count as the margin.
    y = np.array([True] * 20 + [False] * 20)
    tree = y.copy()
    tree[:6] = False       # TPR 14/20 = 0.70, TNR 1.0 -> BA 0.85
    base = y.copy()
    base[:10] = False      # TPR 0.50, TNR 1.0 -> BA 0.75
    decision = runner.decide(y, tree, base)
    assert decision['margin'] < 0.10 and decision['verdict'] == 'selected'


def test_collision_phase():
    row = {'failure_class': 'driving_collision', 'completion_time_s': '2.5', 'goal_distance_m': '5'}
    assert runner.collision_phase(row) == 'start'
    assert runner.collision_phase(row | {'completion_time_s': '9'}) == 'middle'
    assert runner.collision_phase(row | {'completion_time_s': '9', 'goal_distance_m': '0.5'}) == 'goal_approach'
    assert runner.collision_phase({'failure_class': 'reached'}) == ''


def write_source(folder: Path, cases, outcomes):
    """cases: {case: (occupied array, {planner: [(x, y), ...]})}; outcomes: {(case, planner): [...]}."""
    from PIL import Image
    rows = ['case,planner,failure_class,completion_time_s,goal_distance_m']
    for case, (occupied, paths) in cases.items():
        batch = folder / 'batches' / case
        inputs = folder / 'inputs' / case
        batch.mkdir(parents=True)
        inputs.mkdir(parents=True)
        image = np.where(np.flipud(occupied), 0, 254).astype(np.uint8)
        Image.fromarray(image).save(inputs / 'map.pgm')
        (inputs / 'map.yaml').write_text(
            'image: map.pgm\nresolution: 0.1\norigin: [0.0, 0.0, 0.0]\n'
            'source: synthetic test map\nlicense: CC0-1.0\n', encoding='utf-8')
        (batch / 'comparison_manifest.json').write_text(json.dumps({
            'scenario': {'map_path': str(inputs / 'map.yaml'),
                         'start': {'x': 1.0, 'y': 1.0, 'yaw': 0.0}},
            'map_image': str(inputs / 'map.pgm'),
            'map_yaml_sha256': runner.previous.digest(inputs / 'map.yaml'),
            'map_image_sha256': runner.previous.digest(inputs / 'map.pgm')}), encoding='utf-8')
        lines = ['plan_id,waypoint,x_m,y_m,yaw_rad']
        for planner, poses in paths.items():
            lines += [f'{planner},{i},{x},{y},0.0' for i, (x, y) in enumerate(poses)]
        (batch / 'comparison_paths.csv').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    for (case, planner), classes in outcomes.items():
        rows += [f'{case},{planner},{c},1.0,3.0' for c in classes]
    (folder / 'episodes.csv').write_text('\n'.join(rows) + '\n', encoding='utf-8')


def open_map(size=40):
    return np.zeros((size, size), dtype=bool)


def test_collect_units_keeps_every_query_planner_and_counts_planning_failures(tmp_path):
    same = [(1.0, 1.0), (2.0, 1.0)]
    write_source(tmp_path / 's', {'case0': (open_map(), {
        'astar': [(1.0, 1.0), (1.0, 2.0)], 'smoothed_low_clearance': same, 'leadin_rescue_k3': same})},
        {('case0', 'astar'): ['reached'] * 2 + ['driving_collision'],
         ('case0', 'smoothed_low_clearance'): ['reached'] * 3,
         ('case0', 'leadin_rescue_k3'): ['driving_collision'] * 3,
         ('case0', 'hybrid_astar'): ['planning_failure'] * 3})
    units, inputs, excluded = runner.collect_units([str(tmp_path / 's')])
    labels = {u['planner']: u['reached'] for u in units}
    assert labels == {'astar': True, 'smoothed_low_clearance': True, 'leadin_rescue_k3': False}
    assert excluded == {'hybrid_astar': 1}
    assert len(inputs) == 5 and all(len(v) == 64 for v in inputs.values())
    groups = runner.identical_path_groups(units)
    assert groups['distinct_paths'] == 2 and groups['shared_groups'] == 1
    assert groups['label_disagreements'] == [
        f'{tmp_path / "s"}/case0:leadin_rescue_k3;smoothed_low_clearance']


def test_collect_units_refuses_changed_map_and_missing_episodes(tmp_path):
    path = {'astar': [(1.0, 1.0), (2.0, 1.0)]}
    write_source(tmp_path / 'a', {'case0': (open_map(), path)},
                 {('case0', 'astar'): ['reached'] * 3})
    (tmp_path / 'a/inputs/case0/map.yaml').write_text(
        'image: map.pgm\nresolution: 0.2\norigin: [0.0, 0.0, 0.0]\n', encoding='utf-8')
    with pytest.raises(ValueError, match='map_yaml_sha256'):
        runner.collect_units([str(tmp_path / 'a')])
    write_source(tmp_path / 'b', {'case0': (open_map(), path)},
                 {('case0', 'astar'): ['reached'] * 2})
    with pytest.raises(ValueError, match='expected 3 episodes'):
        runner.collect_units([str(tmp_path / 'b')])


def test_run_end_to_end_on_synthetic_source(tmp_path, monkeypatch):
    monkeypatch.setattr(runner.previous, 'repository_state',
                        lambda commit: {'run_commit': 'x', 'tracked_tree_dirty': False,
                                        'prereg_commit': commit})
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
    write_source(tmp_path / 's', cases, outcomes)
    output = tmp_path / 'out'
    decision = runner.run(output, 'prereg', sources=(str(tmp_path / 's'),))
    assert decision['verdict'] == 'undecidable' and decision['units'] == 12 and decision['maps'] == 6
    assert set(decision['per_planner']) == {'astar', 'hybrid_astar'}
    assert {p.name for p in output.iterdir()} == {
        'protocol_start.json', 'features.csv', 'rule.json', 'protocol.json', 'decision.json'}
    with pytest.raises(ValueError, match='exists'):
        runner.run(output, 'prereg', sources=(str(tmp_path / 's'),))
