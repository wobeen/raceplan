"""Footprint-contact development runner (S3-D): model, validation, decision, run.

Only synthetic inputs: the registered exposed labels are read by the registered run alone.
"""
import csv
import importlib.util
import json
from pathlib import Path
import subprocess

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('footprint_dev_runner', ROOT / 'results/footprint_rule_development.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def test_fit_solves_the_penalized_score_equations():
    rng = np.random.default_rng(1)
    x = rng.normal(size=(60, 3)) * [1.0, 5.0, 0.1] + [0.0, 2.0, 1.0]
    y = (x[:, 0] + rng.normal(size=60) > 0).astype(float)
    model = runner.fit_logistic(x, y, penalty=1.0)
    z = (x - model['mean']) / model['scale']
    design = np.column_stack([np.ones(60), z])
    p = runner._sigmoid(design @ model['beta'])
    gradient = design.T @ (p - y) + np.r_[0.0, model['beta'][1:]]
    assert np.allclose(gradient, 0.0, atol=1e-8)
    assert model['beta'][1] > 0          # the informative feature gets the positive weight


def test_a_constant_column_changes_nothing():
    rng = np.random.default_rng(2)
    x = rng.normal(size=(40, 2))
    y = (x[:, 0] > 0).astype(float)
    with_constant = np.column_stack([x, np.ones(40)])
    a = runner.predict_logistic(runner.fit_logistic(x, y), x)
    b = runner.predict_logistic(runner.fit_logistic(with_constant, y), with_constant)
    assert np.allclose(a, b)


def test_a_one_class_training_set_is_refused():
    with pytest.raises(ValueError, match='one class'):
        runner.fit_logistic(np.zeros((5, 1)), np.ones(5))


def test_quasi_separated_data_with_an_outlier_still_converges():
    # every non-contact unit reaches (as in step 2 and step 3'), one extreme bottleneck value
    contact = np.array([0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1], float)
    reached = np.array([1, 1, 1, 1, 1, 1, 0, 0, 0, 1, 0, 0], float)
    bottleneck = np.r_[np.full(11, 1.61), 4.11]
    x = np.column_stack([bottleneck, contact])
    model = runner.fit_logistic(x, reached)
    p = runner.predict_logistic(model, x)
    assert np.all(np.isfinite(model['beta'])) and p[:6].min() > p[6:].max()
    assert runner.fit_logistic(x, reached, penalty=1e-6)['beta'][2] < 0   # nearly separable, still finite


def row(i, map_id, reached, contact=False, source='a', **extra):
    values = {'source': source, 'case': f'c{i}', 'map_id': map_id, 'family': 'offset_islands', 'resolution': 0.1,
              'reached': reached, 'bottleneck_w': 1.6, 'curvature_ratio': 5.0 + i % 3, 'detour': 1.1 + 0.01 * i,
              'min_clearance_w': 0.0 if contact else 0.1, 'resolution_0_1': 1.0, 'family_slalom_walls': 0.0,
              'family_staggered_windows': 0.0, 'family_wall_gap': 0.0, 'contact': float(contact),
              'cluster': map_id}
    return values | extra


def test_leave_one_map_out_never_sees_the_held_out_labels():
    rows = [row(i, f'm{i % 6}', i % 2 == 0, contact=i % 3 == 0) for i in range(24)]
    p = runner.leave_one_map_out(rows, runner.CANDIDATE)
    flipped = [dict(r, reached=not r['reached']) if r['map_id'] == 'm2' else r for r in rows]
    q = runner.leave_one_map_out(flipped, runner.CANDIDATE)
    held = [i for i, r in enumerate(rows) if r['map_id'] == 'm2']
    assert np.allclose(p[held], q[held])
    assert not np.allclose(np.delete(p, held), np.delete(q, held))


def test_maps_sharing_a_raw_astar_path_are_left_out_together():
    rows = [row(i, f'm{i % 6}', i % 2 == 0, contact=i % 3 == 0) for i in range(24)]
    rows = [dict(r, cluster='m0') if r['map_id'] == 'm1' else r for r in rows]
    p = runner.leave_one_map_out(rows, runner.CANDIDATE)
    flipped = [dict(r, reached=not r['reached']) if r['map_id'] == 'm1' else r for r in rows]
    q = runner.leave_one_map_out(flipped, runner.CANDIDATE)
    m0 = [i for i, r in enumerate(rows) if r['map_id'] == 'm0']
    assert np.allclose(p[m0], q[m0])        # m1's labels never trained the model that scores m0


def test_standardization_uses_only_the_training_maps():
    rows = [row(i, f'm{i % 6}', i % 2 == 0, contact=i % 3 == 0) for i in range(24)]
    p = runner.leave_one_map_out(rows, runner.CANDIDATE)
    moved = [dict(r, curvature_ratio=500.0) if r['case'] == 'c2' else r for r in rows]   # c2 is on map m2
    q = runner.leave_one_map_out(moved, runner.CANDIDATE)
    same_map_others = [i for i, r in enumerate(rows) if r['map_id'] == 'm2' and r['case'] != 'c2']
    assert np.allclose(p[same_map_others], q[same_map_others])


def test_maps_weigh_equally_in_the_score():
    rows = [row(0, 'one', True)] + [row(i, 'three', False) for i in range(1, 4)]
    p = np.array([0.0, 0.0, 0.0, 0.0])          # map one: Brier 1, map three: Brier 0
    assert runner.map_score(rows, p) == pytest.approx(0.5)   # not 1/4


def eligible_rows():
    """16 units on 16 maps: 8 reached / 8 failed, 8 contact spread over two sources."""
    return [row(i, f'm{i}', i < 8, contact=i % 2 == 0, source='a' if i % 4 < 2 else 'b') for i in range(16)]


def predictions(rows, brier):
    """Each unit's squared error equals `brier`."""
    e = np.sqrt(brier)
    return np.array([1 - e if r['reached'] else e for r in rows])


@pytest.mark.parametrize('candidate_brier, verdict', [(0.02, 'selected'), (0.0201, 'not_selected')])
def test_gate_is_a_brier_gain_of_two_hundredths(candidate_brier, verdict):
    rows = eligible_rows()
    decision = runner.decide(rows, predictions(rows, 0.04), predictions(rows, candidate_brier))
    assert decision['gain'] == pytest.approx(0.04 - candidate_brier)
    assert decision['verdict'] == verdict


def test_untested_when_contact_sits_in_one_source_or_a_class_is_small():
    rows = [dict(r, source='a') if r['contact'] else r for r in eligible_rows()]
    p = predictions(rows, 0.04)
    assert runner.decide(rows, p, p * 0)['verdict'] == 'untested'
    few_failed = [dict(r, reached=True) if r['case'] in ('c8', 'c9') else r for r in eligible_rows()]
    assert runner.decide(few_failed, p, p * 0)['verdict'] == 'untested'
    few_contact = [dict(r, contact=0.0) if r['case'] in ('c0', 'c2') else r for r in eligible_rows()]
    assert runner.decide(few_contact, p, p * 0)['verdict'] == 'untested'     # 6 contact units
    few_free = [dict(r, contact=1.0) if r['case'] in ('c1', 'c3') else r for r in eligible_rows()]
    assert runner.decide(few_free, p, p * 0)['verdict'] == 'untested'        # 6 non-contact units
    spread = [dict(r, source='c') if r['case'] in ('c0', 'c4') else dict(r, source='d') if r['case'] in ('c2', 'c6')
              else r for r in eligible_rows()]
    assert runner.eligibility(spread)['contact_per_source'] == {'a': 2, 'b': 2, 'c': 2, 'd': 2}
    assert runner.decide(spread, p, p * 0)['verdict'] == 'untested'          # contact spread, each source < 4


@pytest.mark.parametrize('s2_candidate_brier, evidence', [(0.02, True), (0.03, False)])
def test_a_pass_counts_for_s3h_only_if_the_s2_maps_gain_too(s2_candidate_brier, evidence):
    rows = [dict(r, source='s2') if r['source'] == 'b' else r for r in eligible_rows()]
    base = predictions(rows, 0.04)
    candidate = np.array([predictions([r], s2_candidate_brier if r['source'] == 's2' else 0.0)[0] for r in rows])
    decision = runner.decide(rows, base, candidate)
    assert decision['verdict'] == 'selected'
    assert decision['confirmation_gain'] == pytest.approx(0.04 - s2_candidate_brier)
    assert decision['evidence_for_holdout'] is evidence
    key = 'selected' if evidence else 'selected_discovery_driven'
    assert decision['interpretation'] == runner.INTERPRETATION[key]
    assert decision['follow_up'] == runner.FOLLOW_UP[key]


LABEL_HEADER = ('case', 'map_id', 'planner', 'planning_status', 'primary', 'min_clearance_w', 'curvature_ratio',
                'bottleneck_w', 'detour', 'reached')


def write_source(folder: Path, units, shared=()):
    (folder / 'drive').mkdir(parents=True)
    (folder / 'predict/paths').mkdir(parents=True)
    with (folder / 'drive/labelled.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=LABEL_HEADER)
        writer.writeheader()
        writer.writerows(units)
    with (folder / 'predict/queries.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=('case', 'map_id', 'family'))
        writer.writeheader()
        writer.writerows({'case': u['case'], 'map_id': u['map_id'], 'family': 'slalom_walls'}
                         for u in units if u['planner'] == runner.PLANNER)
    for k, u in enumerate(units):
        # raw A* paths differ per query except for the cases in `shared`
        poses = [[0.0, 0.0, 0.0], [1.0, 0.5, 0.0]] if u['case'] in shared else [[0.0, 0.0, 0.0], [float(k), 1.0, 0.0]]
        poses[1][1] += 100.0 * (folder.name == 'y')                         # paths never coincide across sources
        record = {'start': [0, 0, 0], 'goal': [1, 1, 0], 'plans': {'astar': {'poses': poses}}}
        (folder / f"predict/paths/{u['case']}.json").write_text(json.dumps(record), encoding='utf-8')


def synthetic_sources(tmp_path, units_per_source=12):
    sources = {}
    for k, (name, family, res) in enumerate([('x', None, 0.2), ('y', 'wall_gap', 0.1)]):
        units = []
        for i in range(units_per_source):
            units.append({'case': f'{name}{i}', 'map_id': f'map{i // 2}', 'planner': runner.PLANNER,
                          'planning_status': 'success', 'primary': 'True',
                          'min_clearance_w': '0.0' if i % 2 else f'{0.05 + 0.01 * i}',
                          'curvature_ratio': f'{5 + i % 4}', 'bottleneck_w': f'{1.6 + 0.1 * k}',
                          'detour': f'{1.1 + 0.02 * i}', 'reached': 'False' if i % 2 and i % 3 else 'True'})
        units.append({'case': f'{name}h', 'map_id': 'map0', 'planner': 'hybrid_astar', 'planning_status': 'success',
                      'primary': 'True', 'min_clearance_w': '0.0', 'curvature_ratio': '1', 'bottleneck_w': '1',
                      'detour': '1', 'reached': 'False'})
        units.append({'case': f'{name}t', 'map_id': 'map9', 'planner': runner.PLANNER, 'planning_status': 'timeout',
                      'primary': 'False', 'min_clearance_w': '', 'curvature_ratio': '', 'bottleneck_w': '',
                      'detour': '', 'reached': ''})
        write_source(tmp_path / name, units, shared=('x0', 'x2') if name == 'x' else ())   # map0 ~ map1 in x
        sources[name] = {'folder': name, 'resolution': res, 'family': family,
                         'units': units_per_source, 'maps': units_per_source // 2, 'reached': 8, 'contact': 6}
    return sources


def test_load_keeps_planned_inflated_units_and_checks_registered_counts(tmp_path):
    sources = synthetic_sources(tmp_path)
    rows, hashes, path_files = runner.load_units(sources, root=tmp_path)
    assert len(rows) == 24 and {r['source'] for r in rows} == {'x', 'y'}
    assert {r['family'] for r in rows if r['source'] == 'y'} == {'wall_gap'}       # override
    assert {r['family_wall_gap'] for r in rows if r['source'] == 'x'} == {0.0}
    assert sum(r['contact'] for r in rows) == 12                                     # exactly 0.0 is contact
    assert {r['resolution_0_1'] for r in rows if r['source'] == 'x'} == {0.0}
    assert len({r['map_id'] for r in rows}) == 12                                    # map ids kept per source
    assert len({r['cluster'] for r in rows}) == 11                                   # x map0 and map1 share a path
    assert {r['cluster'] for r in rows if r['map_id'] in ('x:map0', 'x:map1')} == {'x:map0'}
    assert len(path_files) == 24 and 'x/predict/paths/x0.json' in hashes
    assert {'x/drive/labelled.csv', 'x/predict/queries.csv', 'y/drive/labelled.csv',
            'y/predict/queries.csv'} <= set(hashes)
    for key, value in (('units', 11), ('maps', 5), ('reached', 9), ('contact', 5)):
        changed = {n: dict(s) for n, s in sources.items()}
        changed['x'][key] = value
        with pytest.raises(ValueError, match='registered'):
            runner.load_units(changed, root=tmp_path)


@pytest.mark.parametrize('column, value, message', [('reached', '', 'no reach label'),
                                                   ('detour', 'nan', 'non-finite')])
def test_load_refuses_blank_labels_and_non_finite_features(tmp_path, column, value, message):
    sources = synthetic_sources(tmp_path)
    path = tmp_path / 'x/drive/labelled.csv'
    rows = list(csv.DictReader(path.open(encoding='utf-8')))
    rows[0][column] = value
    path.unlink()
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=LABEL_HEADER)
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match=message):
        runner.load_units(sources, root=tmp_path)


def test_load_refuses_an_unregistered_family(tmp_path):
    sources = synthetic_sources(tmp_path)
    sources['y']['family'] = None          # its queries.csv family column would then be used
    path = tmp_path / 'y/predict/queries.csv'
    path.write_text(path.read_text(encoding='utf-8').replace('slalom_walls', 'mid'), encoding='utf-8')
    with pytest.raises(ValueError, match='unregistered family'):
        runner.load_units(sources, root=tmp_path)


def test_inputs_must_be_tracked_files():
    runner.check_tracked(['results/README.md'])
    with pytest.raises(subprocess.CalledProcessError):
        runner.check_tracked(['results/analysis/no_such_run/drive/labelled.csv'])


@pytest.mark.parametrize('evidence', [True, False])
def test_run_end_to_end_on_synthetic_sources(tmp_path, monkeypatch, evidence):
    sources = synthetic_sources(tmp_path)
    head = 'a' * 40
    monkeypatch.setattr(runner.previous, 'repository_state',
                        lambda commit: {'run_commit': head, 'tracked_tree_dirty': False, 'prereg_commit': head})
    monkeypatch.setattr(runner, 'check_tracked', lambda paths: None)
    monkeypatch.setattr(runner, 'ROOT', tmp_path)
    monkeypatch.setattr(runner, 'source_files', lambda: [])
    (tmp_path / 'uv.lock').write_text('lock', encoding='utf-8')
    original_load, original_decide = runner.load_units, runner.decide
    monkeypatch.setattr(runner, 'load_units', lambda s: original_load(s, root=tmp_path))
    # the synthetic sources have no s2 maps; force the evidence flag to check that models.json follows it
    monkeypatch.setattr(runner, 'decide', lambda *a: original_decide(*a) | {'evidence_for_holdout': evidence})
    output = tmp_path / 'out'
    decision = runner.run(output, 'HEAD', sources)
    assert decision['counts']['failed'] == 8 and decision['verdict'] in ('selected', 'not_selected')
    for name in ('run_start.json', 'protocol_start.json', 'protocol.json', 'decision.json', 'models.json', 'units.csv'):
        assert (output / name).exists()
    models = json.loads((output / 'models.json').read_text(encoding='utf-8'))
    assert models['frozen'] is evidence
    assert 'contact' in models['candidate']['standardized_coefficients']
    with pytest.raises(ValueError, match='already exists'):
        runner.run(output, 'HEAD', sources)


def test_run_refuses_a_commit_other_than_the_preregistration(tmp_path, monkeypatch):
    monkeypatch.setattr(runner.previous, 'repository_state',
                        lambda commit: {'run_commit': 'b' * 40, 'tracked_tree_dirty': False, 'prereg_commit': 'a' * 40})
    with pytest.raises(ValueError, match='pre-registration commit itself'):
        runner.run(tmp_path / 'out', 'HEAD')
    assert not (tmp_path / 'out').exists()
