"""Corridor held-out runner: generator, bands, clusters, decision, two-phase run.

Tests plan and drive only smoke seed 1993 and plan (never drive) generator development seeds
3000-3005; the pool (2186+) is never generated, planned or driven.
"""
import importlib.util
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("corridor_rule_holdout", ROOT / "results/corridor_rule_holdout.py")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def test_seed_ranges_are_disjoint_from_every_exposed_range():
    pool = set(runner.POOL_SEEDS)
    assert min(pool) == 2186
    exposed = (set(runner.step2.EARLIER_HOLDOUT_SEEDS) | set(range(2108, 2186))
               | set(runner.development.DEV_SEEDS) | set(runner.GENERATOR_DEV_SEEDS)
               | set(runner.SMOKE_SEEDS) | set(runner.step2.SMOKE_SEEDS))
    assert not pool & exposed
    used = {11, 12, 13, 21, 22, 23, 31, 32, 33, 41, 42, 43, 51, 52, 53}
    assert not set(runner.SIMULATION_SEEDS) & used


def test_generator_is_deterministic_and_has_exactly_one_band_gap():
    with pytest.raises(ValueError, match='exposed'):
        runner.generate(2000)
    for seed in runner.SMOKE_SEEDS + runner.GENERATOR_DEV_SEEDS[:3]:
        band, grid, pairs, geometry = runner.generate(seed)
        again = runner.generate(seed)
        assert np.array_equal(grid.occupied, again[1].occupied) and pairs == again[2]
        width = dict(runner.BANDS)[band]
        gaps = [round(g['high'] - g['low'], 6) for g in geometry['gaps']]
        assert gaps.count(width) == 1
        assert all(g == width or runner.WIDE_GAP[0] <= g <= runner.WIDE_GAP[1] for g in gaps)
        assert grid.occupied.shape == runner.SHAPE


@pytest.mark.parametrize('band, expected', [('narrow', 0.968), ('mid', 1.613), ('wide', 2.258)])
def test_query_maximin_matches_the_band(band, expected):
    seed = next(s for s in runner.GENERATOR_DEV_SEEDS if runner.band_of(s)[0] == band)
    _, grid, pairs, _ = runner.generate(seed)
    pair = next(p for p in pairs if p is not None)
    assert runner.step2.query_maximin_w(grid, *pair) == pytest.approx(expected, abs=0.01)


def test_clusters_merge_maps_sharing_an_identical_astar_path():
    rows = [{'map_id': m} for m in 'abc']
    path = [[1.0, 1.0, 0.0], [2.0, 1.0, 0.0]]
    cluster = runner.clusters(rows, {'a_q0': ('a', path), 'b_q0': ('b', path),
                                     'c_q0': ('c', [[1.0, 2.0, 0.0]])})
    assert cluster['a'] == cluster['b'] != cluster['c']


def unit(case, planner, reached, rule, bottleneck, band='mid', primary=True):
    return {'case': case, 'map_id': case, 'planner': planner, 'primary': primary, 'reached': reached,
            'rule_predicts_reached': rule, 'baseline_predicts_reached': planner != 'hybrid_astar',
            'bottleneck_w': bottleneck, 'band': band, 'planning_status': 'success',
            'query_maximin_w': {'narrow': 0.968, 'mid': 1.613, 'wide': 2.258}[band]}


BANDS_OK = {b: 16 for b, _ in runner.BANDS}


def clusters_of(rows):
    return {r['map_id']: r['map_id'] for r in rows}


def test_lower_side_needs_failures_of_paths_that_keep_half_width_but_miss_the_threshold():
    rows = [unit(f'm{i}', 'hybrid_astar', i < 2, False, 1.1) for i in range(12)]   # 10/12 fail
    decision = runner.decide(rows, BANDS_OK, clusters_of(rows))
    assert decision['lower_side']['failure_rate'] == pytest.approx(10 / 12)
    assert decision['verdict'] == 'supported'
    # half of them reach: the threshold does not hold here
    half = [dict(r, reached=i % 2 == 0) for i, r in enumerate(rows)]
    assert runner.decide(half, BANDS_OK, clusters_of(half))['verdict'] == 'not_supported'
    # units that overlap geometrically (bottleneck < 1) or that the rule passes are not lower-side
    other = rows[:11] + [unit('x', 'hybrid_astar', False, False, 0.9),
                         unit('y', 'smoothed_low_clearance', True, True, 1.5),
                         unit('z', 'astar_inflated', False, False, 1.2)]
    short = runner.decide(other, BANDS_OK, clusters_of(other))
    assert short['verdict'] == 'undecidable' and short['lower_side']['units'] == 11


def test_lower_side_counts_clusters_not_maps():
    rows = [unit(f'm{i}', 'hybrid_astar', False, False, 1.1) for i in range(12)]
    merged = {r['map_id']: 'one' if i < 8 else r['map_id'] for i, r in enumerate(rows)}
    decision = runner.decide(rows, BANDS_OK, merged)
    assert decision['lower_side']['clusters'] == 5 and decision['verdict'] == 'undecidable'


@pytest.mark.parametrize('reached, verdict', [(8, 'confirmed'), (6, 'refuted')])
def test_upper_side_is_the_mid_band_precision_of_reach_predictions(reached, verdict):
    upper = [unit(f'u{i}', 'astar_inflated', i < reached, True, 1.61) for i in range(8)]
    upper += [unit('w', 'astar_inflated', False, True, 2.2, band='wide')]   # other band ignored
    decision = runner.decide(upper, BANDS_OK, clusters_of(upper))
    assert decision['upper_side']['units'] == 8 and decision['upper_side']['verdict'] == verdict
    assert runner.decide(upper[:7], BANDS_OK, clusters_of(upper))['upper_side']['verdict'] == 'untested'


def test_upper_side_excludes_low_curvature_exceptions_and_needs_four_maps():
    upper = [unit(f'u{i}', 'astar_inflated', True, True, 1.61) for i in range(8)]
    # failing low-curvature exception units below the threshold do not dilute the precision
    exceptions = [unit(f'e{i}', 'smoothed_low_clearance', False, True, 1.33) for i in range(5)]
    decision = runner.decide(upper + exceptions, BANDS_OK, clusters_of(upper + exceptions))
    assert decision['upper_side']['verdict'] == 'confirmed'
    assert decision['upper_side']['low_curvature_exception_units'] == {'units': 5, 'reached': 0}
    three_maps = [dict(r, map_id=f'm{i % 3}') for i, r in enumerate(upper)]
    assert runner.decide(three_maps, BANDS_OK, {f'm{i}': f'm{i}' for i in range(3)})[
        'upper_side']['verdict'] == 'untested'


def test_lower_side_uses_mid_and_wide_bands_only():
    rows = [unit(f'm{i}', 'hybrid_astar', False, False, 1.1) for i in range(11)]
    rows += [unit(f'n{i}', 'hybrid_astar', False, False, 1.1, band='narrow') for i in range(5)]
    decision = runner.decide(rows, BANDS_OK, clusters_of(rows))
    assert decision['lower_side']['units'] == 11 and decision['verdict'] == 'undecidable'
    assert decision['lower_side']['below_threshold_by_band']['narrow'] == {'units': 5, 'failed': 5}


def test_lower_side_bootstrap_alone_can_fail_and_short_bands_are_undecidable():
    # 16 of 21 fail (0.76) but every failure sits in one cluster among six: the bound is low
    rows = [unit(f'f{i}', 'hybrid_astar', False, False, 1.1) for i in range(16)]
    rows += [unit(f'r{i}', 'hybrid_astar', True, False, 1.1) for i in range(5)]
    cluster = {r['map_id']: ('bad' if r['map_id'].startswith('f') else r['map_id']) for r in rows}
    decision = runner.decide(rows, BANDS_OK, cluster)
    assert decision['lower_side']['clusters'] == 6
    assert decision['lower_side']['unmet_conditions'] == ['bootstrap 2.5th percentile > 0.5']
    assert decision['verdict'] == 'not_supported'
    assert runner.decide(rows, BANDS_OK | {'mid': 11}, clusters_of(rows))['verdict'] == 'undecidable'


@pytest.mark.parametrize('mid_reached, control_reached, key', [
    (4, 8, 'refuted_corridor'), (4, 2, 'refuted_clearance'), (4, None, 'refuted_ambiguous_small'),
    (6, 7, 'refuted_ambiguous_mixed'),    # 0.75 vs 0.875: one unit apart is not a corridor effect
    (0, 6, 'refuted_ambiguous_mixed')])   # control below 0.80 but 0.75 above the mid precision
def test_refuted_interpretation_uses_the_wide_band_control(mid_reached, control_reached, key):
    upper = [unit(f'u{i}', 'astar_inflated', i < mid_reached, True, 1.61) for i in range(8)]
    control = ([] if control_reached is None else
               [unit(f'w{i}', 'astar_inflated', i < control_reached, True, 1.61, band='wide')
                for i in range(8)])
    decision = runner.decide(upper + control, BANDS_OK, clusters_of(upper + control))
    assert decision['upper_side']['verdict'] == 'refuted' == decision['upper_verdict']
    assert decision['upper_side']['interpretation'] == runner.INTERPRETATION[key]


def test_refuted_control_needs_four_maps():
    upper = [unit(f'u{i}', 'astar_inflated', i < 4, True, 1.61) for i in range(8)]
    control = [dict(unit(f'w{i}', 'astar_inflated', True, True, 1.61, band='wide'), map_id=f'w{i % 3}')
               for i in range(8)]
    cluster = clusters_of(upper) | {f'w{i}': f'w{i}' for i in range(3)}
    decision = runner.decide(upper + control, BANDS_OK, cluster)
    assert decision['upper_side']['interpretation'] == runner.INTERPRETATION['refuted_ambiguous_small']


def test_inventory_contains_generator_development_and_smoke_maps(monkeypatch):
    monkeypatch.setattr(runner.step2, 'inventory', lambda: ({}, set()))
    grids, queries = runner.inventory()
    expected = {f'corridor generated seed {s}' for s in runner.GENERATOR_DEV_SEEDS + runner.SMOKE_SEEDS}
    assert set(grids) == expected
    assert len(queries) == 2 * len(expected)


def test_predict_refuses_step2_or_generator_development_seeds(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, 'COMMITTED', tmp_path / 'none')
    for seeds in ((2150,), (3001,)):
        with pytest.raises(ValueError, match='overlaps'):
            runner.predict(tmp_path / f'out{seeds[0]}', 'HEAD', pool_seeds=seeds)


def test_upper_threshold_is_the_frozen_rule_split():
    tree = runner.step2.frozen_rule()
    assert runner.RULE_THRESHOLD == tree['threshold']
    assert runner.rule_dev.FEATURES[tree['feature']] == 'bottleneck_w'


def test_bootstrap_rate_lower_is_seeded_and_clustered():
    values = [1.0] * 6 + [0.0] * 6
    ids = ['a'] * 6 + ['b'] * 6
    first = runner.bootstrap_rate_lower(values, ids, resamples=300)
    assert first == runner.bootstrap_rate_lower(values, ids, resamples=300) == 0.0


def test_describe_marks_untested_holds_and_breaks():
    rows = [unit(f'm{i}', 'hybrid_astar', True, False, 1.2, band='narrow') for i in range(10)]
    rows += [unit(f'w{i}', 'hybrid_astar', False, False, 1.2, band='wide') for i in range(10)]
    band_of_case = {f'm{i}': 'narrow' for i in range(10)} | {f'w{i}': 'wide' for i in range(10)}
    described = runner.describe(rows, [], band_of_case)
    assert described['bands']['narrow']['rule_status'] == 'breaks'
    assert described['bands']['wide']['rule_status'] == 'holds'
    assert described['bands']['mid']['rule_status'] == 'untested'
    assert described['bands']['narrow']['planners']['hybrid_astar'] == {
        'queries': 10, 'planned': 10, 'reached': 10}


def test_build_pool_fills_band_quotas_skips_duplicates_and_stops(monkeypatch):
    from raceplan.common import OccupancyGrid, Pose2D

    def fake_generate(seed):
        rng = np.random.default_rng(seed if seed != 5004 else 5000)   # 5004 duplicates 5000
        occupied = rng.random(runner.SHAPE) < 0.3
        occupied[:, :12] = False
        pair = (Pose2D(0.5, 0.5 + 0.1 * (seed % 7), 0.0), Pose2D(0.9, 3.0, 0.0))
        return runner.band_of(seed)[0], OccupancyGrid(occupied, runner.RESOLUTION), [pair], {}

    monkeypatch.setattr(runner, 'generate', fake_generate)
    kept, report, skipped, last = runner.build_pool(range(5000, 5100), ({}, set()), per_band=2)
    bands = [band for band, *_ in kept.values()]
    assert sorted(bands) == ['mid', 'mid', 'narrow', 'narrow', 'wide', 'wide']
    assert [row['seed'] for row in skipped] == [5004]
    assert last == max(kept) and 5004 not in kept


def test_inflated_astar_cannot_plan_the_narrow_gap_but_plans_the_mid_gap():
    inflated = runner.step2.planners()[runner.INFLATED]
    for band, planned in (('narrow', False), ('mid', True)):
        seed = next(s for s in runner.GENERATOR_DEV_SEEDS if runner.band_of(s)[0] == band)
        _, grid, pairs, geometry = runner.generate(seed)
        gap = next(g for g in geometry['gaps'] if round(g['high'] - g['low'], 6) == geometry['band_gap_m'])
        # a query straight through the band gap
        y = (gap['low'] + gap['high']) / 2
        from raceplan.common import Pose2D
        start, goal = Pose2D(gap['x'] - 0.8, y, 0.0), Pose2D(gap['x'] + gap['thickness'] + 0.8, y, 0.0)
        result = inflated.plan(grid, start, goal, timeout_s=5.0)
        assert (result.status.value == 'success') is planned


def test_predict_then_drive_on_a_smoke_seed(tmp_path, monkeypatch):
    head = runner.previous.git('rev-parse', 'HEAD')
    state = {'run_commit': head, 'tracked_tree_dirty': False, 'prereg_commit': head}
    monkeypatch.setattr(runner.previous, 'repository_state', lambda commit: state)
    monkeypatch.setattr(runner, 'inventory', runner.step2.holdout.inventory_with_development)
    monkeypatch.setattr(runner, 'COMMITTED', tmp_path / 'not_yet_committed')
    monkeypatch.setattr(runner.step2, 'committed_in_git', lambda folder, commit: None)
    output = tmp_path / 'out'
    rows = runner.predict(output, 'HEAD', pool_seeds=runner.SMOKE_SEEDS[:1], per_band=1)
    assert {r['planner'] for r in rows} == set(runner.PLANNERS)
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
    assert decision['verdict'] == 'undecidable'
    assert set(decision['descriptive']['bands']) == {b for b, _ in runner.BANDS}
    for manifest in (output / 'batches').rglob('comparison_manifest.json'):
        assert json.loads(manifest.read_text(encoding='utf-8'))['inflation_radius_m'] == 0.0
    with pytest.raises(ValueError, match='already driven'):
        runner.drive(output, 'HEAD', 'HEAD', committed)
