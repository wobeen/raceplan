"""Resolution held-out runner: same physical maps at 0.1 m, decision, two-phase run.

Tests plan and drive only smoke seed 1991 and generate (never plan) seeds 1990 and 1992; the pool
(2210+) is never generated, planned or driven.
"""
import importlib.util
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("resolution_rule_holdout",
                                              ROOT / "results/resolution_rule_holdout.py")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def test_seed_ranges_are_disjoint_from_every_exposed_range():
    pool = set(runner.POOL_SEEDS)
    assert min(pool) == 2210
    exposed = (set(runner.step2.EARLIER_HOLDOUT_SEEDS) | set(runner.STEP2_SCANNED)
               | set(runner.CORRIDOR_SEEDS) | set(runner.GENERATOR_CHECK_SEEDS)
               | set(runner.corridor.GENERATOR_DEV_SEEDS) | set(runner.SMOKE_SEEDS)
               | set(runner.corridor.SMOKE_SEEDS) | set(runner.step2.SMOKE_SEEDS))
    assert not pool & exposed
    used = set(range(11, 14)) | set(range(21, 24)) | set(range(31, 34)) | set(range(41, 44)) \
        | set(range(51, 54)) | set(range(61, 64))
    assert not set(runner.SIMULATION_SEEDS) & used


@pytest.mark.parametrize('seed', [1991, 1992])
def test_fine_grid_keeps_the_same_physical_obstacles(seed):
    _, coarse, _, rectangles = runner.holdout.generate(seed)
    fine = runner.fine_grid(rectangles)
    assert fine.resolution == 0.1 and fine.occupied.shape == (72, 104)
    blocks = fine.occupied.reshape(36, 2, 52, 2)
    assert np.array_equal(blocks.all(axis=(1, 3)), coarse.occupied)
    assert np.array_equal(blocks.any(axis=(1, 3)), coarse.occupied)


def unit(case, planner, reached, bottleneck, footprint=0.1, primary=True):
    return {'case': case, 'map_id': case, 'planner': planner, 'primary': primary,
            'reached': reached, 'bottleneck_w': bottleneck, 'min_clearance_w': footprint,
            'rule_predicts_reached': bottleneck > runner.RULE_THRESHOLD,
            'baseline_predicts_reached': planner != 'hybrid_astar', 'planning_status': 'success'}


def decide(rows, family=None):
    return runner.decide(rows, {r['case']: (family or {}).get(r['case'], 'f') for r in rows})


@pytest.mark.parametrize('reached, verdict', [(7, 'refuted'), (8, 'confirmed')])
def test_primary_is_the_precision_of_threshold_clearing_units(reached, verdict):
    rows = [unit(f'm{i}', 'astar_inflated', i < reached, 1.61) for i in range(10)]
    rows += [unit('low', 'hybrid_astar', True, 1.2)]                 # below threshold: ignored
    rows += [unit('a', 'astar_inflated', False, 1.9, primary=False)]  # A*-identical: ignored
    decision = decide(rows)
    assert decision['upper']['units'] == 10 and decision['verdict'] == verdict


def test_primary_needs_eight_units_on_four_maps():
    rows = [unit(f'm{i}', 'astar_inflated', True, 1.61) for i in range(7)]
    assert decide(rows)['verdict'] == 'untested'
    three = [dict(unit(f'm{i}', 'astar_inflated', True, 1.61), map_id=f'm{i % 3}') for i in range(9)]
    assert decide(three)['verdict'] == 'untested'


def test_confirmed_carried_by_hybrid_is_not_read_as_resolution_independent():
    rows = [unit(f'i{i}', 'astar_inflated', i < 6, 1.61) for i in range(8)]    # 0.75 alone
    rows += [unit(f'h{i}', 'hybrid_astar', True, 1.5) for i in range(8)]       # all reach
    decision = decide(rows)
    assert decision['verdict'] == 'confirmed'
    assert decision['upper']['inflated_only'] == {'units': 8, 'precision_reached': 0.75}
    assert decision['interpretation'] == runner.INTERPRETATION['confirmed_mixed']


@pytest.mark.parametrize('zero_reached, positive_reached, verdict', [
    (2, 8, 'confirmed'), (6, 8, 'confirmed'),   # 1.00 - 0.75 = 0.25 meets the gap exactly
    (7, 8, 'refuted'), (None, 8, 'untested')])
def test_secondary_compares_footprint_groups_of_inflated_astar(zero_reached, positive_reached, verdict):
    rows = [unit(f'p{i}', 'astar_inflated', i < positive_reached, 1.61, footprint=0.1) for i in range(8)]
    if zero_reached is not None:
        rows += [unit(f'z{i}', 'astar_inflated', i < zero_reached, 1.61, footprint=0.0) for i in range(8)]
    rows += [unit(f'h{i}', 'hybrid_astar', False, 1.61, footprint=0.0) for i in range(8)]  # not inflated
    secondary = decide(rows)['secondary_footprint']
    assert secondary['verdict'] == verdict


def test_secondary_needs_four_maps_per_group():
    rows = [dict(unit(f'p{i}', 'astar_inflated', True, 1.61, footprint=0.1), map_id=f'p{i % 3}')
            for i in range(8)]
    rows += [unit(f'z{i}', 'astar_inflated', False, 1.61, footprint=0.0) for i in range(8)]
    assert decide(rows)['secondary_footprint']['verdict'] == 'untested'


def test_secondary_evidence_needs_the_same_direction_inside_families():
    rows = [unit(f'p{i}', 'astar_inflated', True, 1.61, footprint=0.1) for i in range(8)]
    rows += [unit(f'z{i}', 'astar_inflated', i < 2, 1.61, footprint=0.0) for i in range(8)]
    pooled = {f'p{i}': 'islands' for i in range(4)} | {f'z{i}': 'walls' for i in range(4)}
    pooled |= {f'p{i}': 'walls' for i in range(4, 8)} | {f'z{i}': 'walls' for i in range(4, 8)}
    secondary = decide(rows, pooled)['secondary_footprint']
    assert secondary['verdict'] == 'confirmed'
    assert secondary['eligible_families'] == ['walls'] and secondary['evidence_for_follow_up'] is True
    # inside "walls" zero-footprint paths reach as often as positive ones: no follow-up evidence
    flipped = [dict(r, reached=True) if r['case'] in {f'z{i}' for i in range(4, 8)} else r for r in rows]
    flipped = [dict(r, reached=False) if r['case'] in {f'p{i}' for i in range(4, 8)} else r for r in flipped]
    secondary = decide(flipped, pooled)['secondary_footprint']
    assert secondary['family_consistent'] is False and secondary['evidence_for_follow_up'] is False


def test_check_pool_refuses_short_families_and_changed_geometry():
    family, coarse, pairs, rectangles = runner.holdout.generate(1991)
    with pytest.raises(ValueError, match='quota'):
        runner.check_pool({1991: (family, coarse, pairs, rectangles)}, per_family=1)
    pool = {seed: runner.holdout.generate(seed) for seed in (1990, 1991, 1992)}
    runner.check_pool(pool, per_family=1)
    family, coarse, pairs, rectangles = pool[1991]
    pool[1991] = (family, coarse, pairs, rectangles + [(5.05, 3.05, 5.15, 3.15)])
    with pytest.raises(ValueError, match='differs'):
        runner.check_pool(pool, per_family=1)


def test_inventory_adds_step2_scanned_check_and_smoke_maps(monkeypatch):
    monkeypatch.setattr(runner.step2, 'inventory', lambda: ({}, set()))
    grids, _ = runner.inventory()
    expected = {f'generated seed {s}' for s in runner.STEP2_SCANNED + runner.GENERATOR_CHECK_SEEDS
                + runner.SMOKE_SEEDS}
    assert set(grids) == expected


def test_predict_refuses_exposed_or_check_seeds(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, 'COMMITTED', tmp_path / 'none')
    for seed in (2050, 2150, 2200, 3007):
        with pytest.raises(ValueError, match='overlaps'):
            runner.predict(tmp_path / f'out{seed}', 'HEAD', pool_seeds=(seed,))


def test_predict_then_drive_on_a_smoke_seed(tmp_path, monkeypatch):
    head = runner.previous.git('rev-parse', 'HEAD')
    state = {'run_commit': head, 'tracked_tree_dirty': False, 'prereg_commit': head}
    monkeypatch.setattr(runner.previous, 'repository_state', lambda commit: state)
    monkeypatch.setattr(runner, 'inventory', lambda: ({}, set()))
    monkeypatch.setattr(runner, 'COMMITTED', tmp_path / 'not_yet_committed')
    monkeypatch.setattr(runner.step2, 'committed_in_git', lambda folder, commit: None)
    output = tmp_path / 'out'
    monkeypatch.setattr(runner, 'check_pool', lambda pool, per_family: None)   # one family only
    rows = runner.predict(output, 'HEAD', pool_seeds=runner.SMOKE_SEEDS[:1], per_family=1)
    assert {r['planner'] for r in rows} == set(runner.PLANNERS)
    yaml_text = next((output / 'inputs').rglob('map.yaml')).read_text(encoding='utf-8')
    assert 'resolution: 0.1' in yaml_text
    committed = tmp_path / 'committed'
    shutil.copytree(output / 'paths', committed / 'paths')
    for name in runner.PREDICTION_FILES:
        shutil.copy(output / name, committed / name)
    rule = runner.DECISION_RULE
    monkeypatch.setattr(runner, 'DECISION_RULE', rule + ' ')
    with pytest.raises(ValueError, match='decision rule'):
        runner.drive(output, 'HEAD', 'HEAD', committed)
    monkeypatch.setattr(runner, 'DECISION_RULE', rule)
    decision = runner.drive(output, 'HEAD', 'HEAD', committed)
    assert decision['verdict'] == 'untested'
    for manifest in (output / 'batches').rglob('comparison_manifest.json'):
        assert json.loads(manifest.read_text(encoding='utf-8'))['inflation_radius_m'] == 0.0
    with pytest.raises(ValueError, match='already driven'):
        runner.drive(output, 'HEAD', 'HEAD', committed)
