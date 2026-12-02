"""Failure-rule held-out runner: frozen inputs, planners, replay, decision, two-phase run.

Tests plan and drive only smoke seed 1995 (outside the pool 2108+ and every exposed
range); no pool seed is planned or driven.
"""
import importlib.util
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from raceplan.common import OccupancyGrid, Pose2D
from raceplan.metrics import Clearance

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("failure_rule_holdout", ROOT / "results/failure_rule_holdout.py")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def corridor(gap_cells):
    """10.4 x 3.6 m map: a wall across the middle with a vertical gap of ``gap_cells``."""
    occupied = np.zeros((18, 52), dtype=bool)
    occupied[[0, -1], :] = True
    occupied[:, [0, -1]] = True
    occupied[1:-1, 25:27] = True
    occupied[8:8 + gap_cells, 25:27] = False
    return OccupancyGrid(occupied, 0.2)


def test_seed_ranges_do_not_overlap_exposed_or_smoke_seeds():
    assert min(runner.POOL_SEEDS) == 2108 == max(runner.EARLIER_HOLDOUT_SEEDS) + 1
    exposed = set(runner.holdout.DEVELOPMENT_GENERATED + runner.holdout.SMOKE_SEEDS
                  + runner.EARLIER_HOLDOUT_SEEDS + runner.SMOKE_SEEDS)
    assert not exposed & set(runner.POOL_SEEDS)
    assert not set(runner.SIMULATION_SEEDS) & {11, 12, 13, 21, 22, 23, 31, 32, 33, 41, 42, 43}


def test_frozen_rule_and_baseline():
    tree = runner.frozen_rule()
    assert tree['feature'] == runner.rule_dev.FEATURES.index('bottleneck_w')
    assert runner.frozen_baseline() == {'astar': False, 'astar_inflated': True,
                                        'hybrid_astar': False, 'smoothed_low_clearance': True}


def test_frozen_rule_refuses_a_changed_hash(monkeypatch):
    monkeypatch.setattr(runner, 'RULE_SHA256', '0' * 64)
    with pytest.raises(ValueError, match='frozen'):
        runner.frozen_rule()


def test_inflated_astar_keeps_half_width_and_refuses_one_cell_gaps():
    planner = runner.planners()[runner.INFLATED]
    start, goal = Pose2D(1.1, 1.7, 0.0), Pose2D(9.3, 1.7, 0.0)
    narrow = corridor(1)
    assert runner.AStarPlanner().plan(narrow, start, goal).status.value == 'success'
    assert planner.plan(narrow, start, goal).status.value != 'success'
    wide = corridor(5)
    result = planner.plan(wide, start, goal)
    assert result.status.value == 'success'
    clearance = Clearance(wide)
    half_width = runner.baseline_vehicle().width / 2
    assert min(clearance.point(p) for p in result.path.poses) >= half_width


def test_replay_returns_the_recorded_plan_and_refuses_another_query(tmp_path, monkeypatch):
    from raceplan.planners.custom import load_custom_planner
    replay = load_custom_planner(f'{runner.REPLAY_PLUGIN}:ReplayHybridAStar')[0]
    record = {'start': [1.0, 1.0, 0.0], 'goal': [3.0, 1.0, 0.0], 'plans': {'hybrid_astar': {
        'status': 'success', 'poses': [[1.0, 1.0, 0.0], [3.0, 1.0, 0.0]], 'cost': 2.0,
        'expanded_nodes': 7, 'planning_time_s': 0.1, 'metadata': {'k': 'v'}}}}
    path = tmp_path / 'case.json'
    path.write_text(json.dumps(record), encoding='utf-8')
    monkeypatch.setenv('RACEPLAN_REPLAY_FILE', str(path))
    grid = corridor(5)
    result = replay.plan(grid, Pose2D(1.0, 1.0, 0.0), Pose2D(3.0, 1.0, 0.0))
    assert [(p.x, p.y) for p in result.path.poses] == [(1.0, 1.0), (3.0, 1.0)]
    assert result.metadata['replayed'] and result.expanded_nodes == 7
    with pytest.raises(ValueError, match='belong'):
        replay.plan(grid, Pose2D(1.0, 1.2, 0.0), Pose2D(3.0, 1.0, 0.0))


def test_query_maximin_is_limited_by_the_gap():
    start, goal = Pose2D(1.1, 1.7, 0.0), Pose2D(9.3, 1.7, 0.0)
    width = runner.baseline_vehicle().width
    # a five-cell (1.0 m) gap: the middle cell centre is 0.5 m from both gap edges
    wide = runner.query_maximin_w(corridor(5), start, goal)
    assert wide == pytest.approx(2 * 0.5 / width)
    narrow = runner.query_maximin_w(corridor(1), start, goal)
    assert narrow == pytest.approx(2 * 0.1 / width)
    closed = runner.query_maximin_w(corridor(0), start, goal)
    assert closed == 0.0


def unit(case, planner, reached, rule, base=False, primary=True, map_id=None):
    return {'case': case, 'map_id': map_id or case, 'planner': planner, 'primary': primary,
            'reached': reached, 'rule_predicts_reached': rule, 'baseline_predicts_reached': base,
            'planning_status': 'success', 'query_maximin_w': 2.0, 'bottleneck_w': 1.4}


def seen_rows():
    rows = [unit(f'm{i}', 'hybrid_astar', i % 2 == 0, i % 2 == 0) for i in range(20)]
    rows += [unit(f'm{i}', 'astar', False, True, primary=False) for i in range(20)]  # ignored
    return rows


def test_decide_part_a_uses_seen_primary_units_and_all_three_conditions():
    decision = runner.decide(seen_rows())
    assert decision['seen_primary_units'] == 20 and decision['rule_balanced_accuracy_seen'] == 1.0
    assert decision['verdict'] == 'supported' and decision['bootstrap_lower'] == 1.0
    # the baseline gets everything right too: the seen margin fails
    same = [dict(r, baseline_predicts_reached=r['reached']) for r in seen_rows()]
    assert runner.decide(same)['unmet_conditions'] == ['seen margin over baseline >= 0.1']
    assert runner.decide(seen_rows()[:10])['verdict'] == 'undecidable'


def test_unseen_planner_cannot_move_the_seen_margin():
    # inflated A* units where rule and baseline agree (both "reached") but half fail
    extra = [unit(f'm{i}', 'astar_inflated', i % 2 == 0, True, base=True) for i in range(20)]
    with_unseen = runner.decide(seen_rows() + extra)
    alone = runner.decide(seen_rows())
    for key in ('seen_margin', 'rule_balanced_accuracy_seen', 'bootstrap_lower', 'verdict'):
        assert with_unseen[key] == alone[key]
    assert with_unseen['unseen_planner'] == {'units': 20, 'predicted_reached': 20,
                                             'precision_reached': 0.5, 'verdict': 'refuted'}
    assert with_unseen['interpretation'] == runner.INTERPRETATION['supported', 'refuted']


@pytest.mark.parametrize('reached, predicted, verdict', [
    (8, 8, 'confirmed'), (6, 8, 'refuted'), (7, 7, 'untested')])
def test_unseen_planner_precision(reached, predicted, verdict):
    extra = [unit(f'm{i}', 'astar_inflated', i < reached, i < predicted) for i in range(10)]
    assert runner.decide(seen_rows() + extra)['unseen_planner']['verdict'] == verdict


def test_bootstrap_is_seeded_and_clusters_by_map():
    rows = [unit('a', 'x', True, True), unit('a', 'x', False, False),
            unit('b', 'x', True, False), unit('b', 'x', False, True)] * 3
    y = [r['reached'] for r in rows]
    p = [r['rule_predicts_reached'] for r in rows]
    maps = [r['map_id'] for r in rows]
    first = runner.bootstrap_lower(y, p, maps, resamples=200)
    assert first == runner.bootstrap_lower(y, p, maps, resamples=200)
    assert first[0] == 0.0   # a resample made only of map b scores 0


def test_check_driven_detects_changed_path_or_status():
    record = {'plans': {name: {'status': 'success', 'poses': [[1.0, 1.0, 0.0], [2.0, 1.0, 0.0]]}
                        for name in runner.PLANNERS}}
    episodes = [{'planner': name, 'simulation_seed': str(seed), 'planning_status': 'success'}
                for name in runner.PLANNERS for seed in runner.SIMULATION_SEEDS]
    driven = {name: [[1.0, 1.0, 0.0], [2.0, 1.0, 0.0]] for name in runner.PLANNERS}
    runner.check_driven('c', record, episodes, driven)
    with pytest.raises(ValueError, match='path'):
        runner.check_driven('c', record, episodes, driven | {'hybrid_astar': [[1.0, 1.0, 0.0]]})
    episodes[0] = episodes[0] | {'planning_status': 'timeout'}
    with pytest.raises(ValueError, match='status'):
        runner.check_driven('c', record, episodes, driven)


def test_replay_of_a_failed_plan(tmp_path, monkeypatch):
    from raceplan.planners.custom import load_custom_planner
    replay = load_custom_planner(f'{runner.REPLAY_PLUGIN}:ReplaySmoothed')[0]
    record = {'start': [1.0, 1.0, 0.0], 'goal': [3.0, 1.0, 0.0], 'plans': {'smoothed_low_clearance': {
        'status': 'timeout', 'poses': [], 'cost': 0.0, 'expanded_nodes': 3,
        'planning_time_s': 2.0, 'metadata': {}}}}
    path = tmp_path / 'case.json'
    path.write_text(json.dumps(record), encoding='utf-8')
    monkeypatch.setenv('RACEPLAN_REPLAY_FILE', str(path))
    result = replay.plan(corridor(5), Pose2D(1.0, 1.0, 0.0), Pose2D(3.0, 1.0, 0.0))
    assert result.status.value == 'timeout' and result.path is None


def test_committed_predictions_must_be_tracked(tmp_path):
    folder = tmp_path / 'committed'
    folder.mkdir()
    with pytest.raises(ValueError, match='predictions commit'):
        runner.committed_in_git(folder, 'HEAD')


def test_committed_predictions_must_be_unchanged_since_the_predictions_commit(tmp_path, monkeypatch):
    import subprocess
    repo = tmp_path / 'repo'
    folder = repo / 'predict'
    folder.mkdir(parents=True)
    for name in runner.PREDICTION_FILES:
        (folder / name).write_text(name, encoding='utf-8')
    git = ['git', '-c', 'user.email=t@t', '-c', 'user.name=t', '-c', 'core.autocrlf=false']
    subprocess.run(git + ['init', '-q'], cwd=repo, check=True)
    subprocess.run(git + ['add', '.'], cwd=repo, check=True)
    subprocess.run(git + ['commit', '-qm', 'predictions'], cwd=repo, check=True)
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=repo, check=True,
                            capture_output=True, text=True).stdout.strip()
    monkeypatch.setattr(runner, 'ROOT', repo)
    runner.committed_in_git(folder, commit)
    (folder / 'queries.csv').write_text('edited', encoding='utf-8')
    subprocess.run(git + ['commit', '-qam', 'edit'], cwd=repo, check=True)
    with pytest.raises(ValueError, match='changed after'):
        runner.committed_in_git(folder, commit)


def test_primary_excludes_paths_identical_to_astar_and_inflated_paths_predict_reached():
    grid = corridor(5)
    start, goal = Pose2D(1.1, 1.7, 0.0), Pose2D(9.3, 1.7, 0.0)
    instances = runner.planners()
    plans = {}
    for name in runner.PLANNERS:
        result = (instances[runner.ASTAR] if name == runner.SMOOTHED else instances[name]).plan(
            grid, start, goal, timeout_s=2.0)
        plans[name] = {'status': result.status.value,
                       'poses': [[p.x, p.y, p.yaw] for p in result.path.poses] if result.path else []}

    class Loaded:
        pass
    loaded = Loaded()
    loaded.start, loaded.goal = start, goal
    rows = {r['planner']: r for r in runner.prediction_rows(
        'c', {'plans': plans}, loaded, grid, 'm', runner.frozen_rule(), runner.frozen_baseline())}
    assert rows['astar']['primary'] is False and rows['smoothed_low_clearance']['primary'] is False
    inflated = rows['astar_inflated']
    assert inflated['primary'] is True and inflated['bottleneck_w'] >= 1.82
    assert inflated['rule_predicts_reached'] is True and inflated['baseline_predicts_reached'] is True


def test_predict_then_drive_on_a_smoke_seed(tmp_path, monkeypatch):
    head = runner.previous.git('rev-parse', 'HEAD')
    state = {'run_commit': head, 'tracked_tree_dirty': False, 'prereg_commit': head}
    monkeypatch.setattr(runner.previous, 'repository_state', lambda commit: state)
    monkeypatch.setattr(runner, 'inventory', runner.holdout.inventory_with_development)
    monkeypatch.setattr(runner, 'COMMITTED', tmp_path / 'not_yet_committed')
    monkeypatch.setattr(runner, 'committed_in_git', lambda folder, commit: None)
    output = tmp_path / 'out'
    rows = runner.predict(output, 'HEAD', pool_seeds=runner.SMOKE_SEEDS[:1], per_family=1)
    assert {r['planner'] for r in rows} == set(runner.PLANNERS)
    assert all(r['same_as_astar'] is True for r in rows if r['planner'] == 'astar')
    committed = tmp_path / 'committed'
    shutil.copytree(output / 'paths', committed / 'paths')
    for name in runner.PREDICTION_FILES:
        shutil.copy(output / name, committed / name)

    def refused(match, edit, restore):
        edit()
        with pytest.raises(ValueError, match=match):
            runner.drive(output, 'HEAD', 'HEAD', committed)
        restore()
        assert not (output / 'drive_start.json').exists()

    original = (committed / 'predictions.csv').read_bytes()
    refused('committed predictions',
            lambda: (committed / 'predictions.csv').write_text('changed', encoding='utf-8'),
            lambda: (committed / 'predictions.csv').write_bytes(original))
    path_file = next((output / 'paths').iterdir())
    path_bytes = path_file.read_bytes()
    refused('replay path', lambda: path_file.write_bytes(path_bytes + b' '),
            lambda: path_file.write_bytes(path_bytes))
    map_file = next((output / 'inputs').rglob('map.yaml'))
    map_bytes = map_file.read_bytes()
    refused('input files', lambda: map_file.write_bytes(map_bytes + b'\n'),
            lambda: map_file.write_bytes(map_bytes))
    parent = runner.previous.git('rev-parse', 'HEAD~1')
    refused('ancestor', lambda: state.update(prereg_commit=parent),
            lambda: state.update(prereg_commit=head))
    rule = runner.DECISION_RULE
    refused('decision rule', lambda: monkeypatch.setattr(runner, 'DECISION_RULE', rule + ' '),
            lambda: monkeypatch.setattr(runner, 'DECISION_RULE', rule))
    sources = runner.source_files
    refused('source files', lambda: monkeypatch.setattr(
        runner, 'source_files', lambda: sources() + [ROOT / 'pyproject.toml']),
        lambda: monkeypatch.setattr(runner, 'source_files', sources))
    # a consistent edit of raw and committed predictions still fails the recomputation
    raw = (output / 'predictions.csv').read_text(encoding='utf-8')
    flipped = raw.replace('True', 'Frue', 1).replace('False', 'True', 1).replace('Frue', 'False', 1)

    def flip():
        for target in (output, committed):
            (target / 'predictions.csv').write_text(flipped, encoding='utf-8')

    def unflip():
        for target in (output, committed):
            (target / 'predictions.csv').write_text(raw, encoding='utf-8')
    refused('frozen rule', flip, unflip)

    decision = runner.drive(output, 'HEAD', 'HEAD', committed)
    assert decision['verdict'] == 'undecidable'
    labelled = runner.previous.read_csv(output / 'labelled.csv')
    assert all(r['reached'] in ('True', 'False') for r in labelled if r['planning_status'] == 'success')
    for manifest in (output / 'batches').rglob('comparison_manifest.json'):
        data = json.loads(manifest.read_text(encoding='utf-8'))
        assert data['inflation_radius_m'] == 0.0
        assert {'astar_inflated', 'hybrid_astar', 'smoothed_low_clearance'} <= set(data['custom_planner_sources'])
    with pytest.raises(ValueError, match='already driven'):
        runner.drive(output, 'HEAD', 'HEAD', committed)
    monkeypatch.setattr(runner, 'COMMITTED', committed)
    with pytest.raises(ValueError, match='once'):
        runner.predict(tmp_path / 'again', 'HEAD', pool_seeds=runner.SMOKE_SEEDS[:1], per_family=1)
