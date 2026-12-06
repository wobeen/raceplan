"""The explorer with runs that drive several path trackers (planner x tracker x seed)."""
import dataclasses
import http.client
import json
from pathlib import Path
from threading import Thread

import pytest

from raceplan import workflow
from raceplan.controllers import TRACKERS
from raceplan.gui import jobs as gui_jobs
from raceplan.gui.analysis import BadQuery
from raceplan.gui.data import Explorer
from raceplan.gui.jobs import JobError, Jobs, _tracker_keys
from raceplan.gui.planner_scan import classes
from raceplan.gui.server import make_server

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = ROOT / 'scenarios/demo.yaml'
STEERING = '''
from raceplan.controllers import SteeringLaw
import raceplan.controllers.steering as laws


class Straight(SteeringLaw):
    name = 'straight'

    def steer(self, pose, speed, state):
        return 0.0


class Stan(laws.StanleySteering):
    pass


class Other:
    pass
'''


@pytest.fixture(scope='module')
def runs(tmp_path_factory):
    root = tmp_path_factory.mktemp('tracker_runs')
    common = [str(SCENARIO), '--planners', 'astar', 'dijkstra', '--simulation-seeds', '0', '1']
    assert workflow.main([*common, '--output-dir', str(root / 'two'), '--trackers', 'pure_pursuit', 'stanley']) == 0
    assert workflow.main([*common, '--output-dir', str(root / 'pp')]) == 0
    assert workflow.main([*common, '--output-dir', str(root / 'st'), '--trackers', 'stanley']) == 0
    return root


def test_a_two_tracker_run_opens_with_one_unit_per_planner_and_tracker(runs):
    explorer = Explorer(runs)
    run = explorer.run('two')
    assert run['trackers'] == ['pure_pursuit', 'stanley'] and run['multi_tracker'] is True
    case = run['cases'][0]
    assert [unit['id'] for unit in case['units']] == ['astar:pure_pursuit', 'astar:stanley', 'dijkstra:pure_pursuit',
                                                      'dijkstra:stanley']
    assert case['units'][1]['label'] == 'astar · Stanley' and case['baseline_tracker'] == 'pure_pursuit'
    assert len(case['episodes']) == 8 and {episode['unit'] for episode in case['episodes']} == {
        unit['id'] for unit in case['units']}
    assert {(pair['unit'], pair['pairing']) for pair in case['pairs']} == {
        ('dijkstra:pure_pursuit', 'planner'), ('dijkstra:stanley', 'planner'),
        ('astar:stanley', 'tracker'), ('dijkstra:stanley', 'tracker')}
    detail = explorer.case('two', 'batch')
    assert set(detail['traces']) == {episode['episode_id'] for episode in case['episodes']}
    meta = {item['id']: item['meta'] for item in explorer.runs()}
    assert [item['kind'] for item in meta['two']['trackers']] == ['pure_pursuit', 'stanley']


def test_paired_delta_pairs_planners_under_one_tracker_or_trackers_of_one_planner(runs):
    explorer = Explorer(runs)
    by_tracker = explorer.compare('two', 'batch', 'delta', pairing='tracker')
    assert by_tracker['pairing'] == 'tracker' and by_tracker['baseline_tracker'] == 'pure_pursuit'
    assert [(lane['unit'], lane['baseline_unit']) for lane in by_tracker['lanes']] == [
        ('astar:stanley', 'astar:pure_pursuit'), ('dijkstra:stanley', 'dijkstra:pure_pursuit')]
    assert by_tracker['candidate'] == 4 and by_tracker['plotted'] + sum(by_tracker['excluded'].values()) == 4
    by_planner = explorer.compare('two', 'batch', 'delta')
    assert [(lane['unit'], lane['baseline_unit']) for lane in by_planner['lanes']] == [
        ('dijkstra:pure_pursuit', 'astar:pure_pursuit'), ('dijkstra:stanley', 'astar:stanley')]
    only = explorer.compare('two', 'batch', 'delta', pairing='tracker', planners=['dijkstra'])  # A bare planner: all its trackers.
    assert [lane['unit'] for lane in only['lanes']] == ['dijkstra:stanley']
    scatter = explorer.compare('two', 'batch', 'scatter', planners=['astar:stanley'])
    assert scatter['records'] == 2 and {point['unit'] for point in scatter['points']} <= {'astar:stanley'}
    replay = explorer.replay('two', 'batch', 'astar:pure_pursuit', 'astar:stanley', 0)
    assert (replay['a']['tracker'], replay['b']['tracker']) == ('pure_pursuit', 'stanley')
    with pytest.raises(BadQuery):
        explorer.replay('two', 'batch', 'astar', 'dijkstra', 0)  # Ambiguous with two trackers.
    with pytest.raises(BadQuery):
        explorer.compare('pp', 'batch', 'delta', pairing='tracker')
    with pytest.raises(BadQuery):
        explorer.compare('two', 'batch', 'delta', pairing='seed')


def test_a_single_tracker_run_keeps_planner_names_as_units(runs):
    case = Explorer(runs).run('pp')['cases'][0]
    assert [unit['id'] for unit in case['units']] == ['astar', 'dijkstra'] and case['multi_tracker'] is False
    assert {episode['unit'] for episode in case['episodes']} == {'astar', 'dijkstra'}
    lanes = Explorer(runs).compare('pp', 'batch', 'delta')['lanes']
    assert [lane['planner'] for lane in lanes] == ['dijkstra'] and lanes[0]['unit'] == 'dijkstra'


def test_delta_endpoint_takes_the_pairing(runs):
    server = make_server(runs)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        def get(path):
            connection = http.client.HTTPConnection('127.0.0.1', server.server_address[1], timeout=30)
            connection.request('GET', path, headers={'Host': f'127.0.0.1:{server.server_address[1]}'})
            response = connection.getresponse()
            body = response.read()
            connection.close()
            return response.status, json.loads(body)
        status, body = get('/api/compare/delta?run=two&case=batch&pairing=tracker')
        assert status == 200 and [lane['unit'] for lane in body['lanes']] == ['astar:stanley', 'dijkstra:stanley']
        assert get('/api/compare/delta?run=pp&case=batch&pairing=tracker')[0] == 400
        status, options = get('/api/run-options')
        assert status == 200 and options['trackers'] == []  # Read-only explorer: nothing to run.
    finally:
        server.shutdown()
        server.server_close()


def test_runs_that_differ_only_in_their_one_tracker_are_compared(runs):
    explorer = Explorer(runs)
    answer = explorer.compare_runs('st', 'pp')
    result = answer['result']
    assert result['scope'] == 'full' and result['case_counts'] == {'compared': 1}
    change = result['tracker_change']
    assert (change['a']['kind'], change['b']['kind'], change['changed'], change['text']) == (
        'pure_pursuit', 'stanley', ['kind'], 'Pure Pursuit → Stanley')
    assert [item['unit'] for item in result['planners']] == ['astar', 'dijkstra']
    assert all(item['paired'] == 2 for item in result['planners'])
    assert explorer.compare_runs('pp', 'st')['result']['tracker_change']['text'] == 'Stanley → Pure Pursuit'
    mixed = explorer.compare_runs('two', 'pp')['result']  # Several trackers on one side: trackers must match.
    assert mixed['case_counts'] == {'condition_changed': 1} and mixed['tracker_change'] is None
    assert explorer.compare_runs('pp')['a'] is None  # An earlier run with another tracker is never "the previous run".


def test_run_requests_take_trackers_and_count_them_in_the_episode_limit(tmp_path, monkeypatch):
    jobs = Jobs(tmp_path, ROOT / 'scenarios')
    good = {'scenario': 'demo.yaml', 'planners': ['astar'], 'seeds': [0]}
    spec = jobs.validate({**good, 'trackers': ['pure_pursuit', 'stanley'], 'baseline_tracker': 'stanley'})
    assert spec['trackers'] == ['pure_pursuit', 'stanley'] and spec['baseline_tracker'] == 'stanley'
    assert jobs.validate(good)['trackers'] == ['pure_pursuit'] and _tracker_keys(jobs.validate(good)) == {}
    assert _tracker_keys(spec) == {'trackers': ['pure_pursuit', 'stanley'], 'baseline_tracker': 'stanley'}
    for change in ({'trackers': []}, {'trackers': ['nope']}, {'trackers': 'stanley'}, {'trackers': ['stanley', 'stanley']},
                   {'trackers': [['stanley']]}, {'baseline_tracker': 'stanley'}, {'baseline_tracker': 3},
                   {'custom_trackers': [str(tmp_path / 'missing.py') + ':Law'], 'trust_user_code': True}):
        with pytest.raises(JobError):
            jobs.validate({**good, **change})
    law = tmp_path / 'law.py'
    law.write_text(STEERING, encoding='utf-8')
    with pytest.raises(JobError, match='trust_user_code'):
        jobs.validate({**good, 'custom_trackers': [f'{law}:Straight']})
    custom = jobs.validate({**good, 'custom_trackers': [f'{law}:Straight'], 'baseline_tracker': 'straight',
                            'trust_user_code': True})
    assert custom['custom_trackers'] == [f'{law.resolve()}:Straight']
    monkeypatch.setitem(TRACKERS, 'stanley', dataclasses.replace(TRACKERS['stanley'], unavailable=lambda: 'no solver here'))
    with pytest.raises(JobError, match='no solver here'):
        jobs.validate({**good, 'trackers': ['stanley']})
    monkeypatch.setattr(gui_jobs, 'MAX_EPISODES', 60)
    many = {**good, 'planners': ['astar', 'dijkstra', 'hybrid_astar'], 'seeds': list(range(20))}
    assert jobs.validate(many)  # 1 x 20 x 3 = 60 episodes
    with pytest.raises(JobError, match='planners x trackers'):
        jobs.validate({**many, 'trackers': ['pure_pursuit', 'lqr']})  # x 2 trackers = 120


def test_a_suite_run_request_passes_its_trackers_to_the_suite(tmp_path):
    import yaml
    jobs = Jobs(tmp_path, ROOT / 'scenarios')
    spec = jobs.validate({'scenarios': ['demo.yaml', 'validation_open.yaml'], 'planners': ['astar'], 'seeds': [0],
                          'trackers': ['pure_pursuit', 'stanley']})
    path = jobs._suite_config(spec)  # Checked by raceplan.suite's own loader.
    config = yaml.safe_load(path.read_text(encoding='utf-8'))
    assert config['trackers'] == ['pure_pursuit', 'stanley'] and 'custom_trackers' not in config


def test_steering_law_classes_are_found_without_running_the_file(tmp_path):
    law = tmp_path / 'law.py'
    law.write_text(STEERING, encoding='utf-8')
    found = classes(str(law), 'tracker')
    assert [(item['name'], item['base']) for item in found['trackers']] == [('Straight', 'SteeringLaw'),
                                                                           ('Stan', 'StanleySteering')]
    assert [item['name'] for item in found['other']] == ['Other']
    assert classes(str(law))['planners'] == []
    with pytest.raises(ValueError):
        classes(str(law), 'robot')


def test_watch_command_takes_trackers_and_user_steering_laws(tmp_path):
    from raceplan.gui import watch
    args = watch._parser().parse_args(['--scenario', str(SCENARIO), '--trackers', 'pure_pursuit', 'stanley',
                                       '--custom-tracker', 'law.py:Straight'])
    assert args.trackers == ['pure_pursuit', 'stanley'] and args.custom_tracker == ['law.py:Straight']
    assert args.custom_planners == []
    with pytest.raises(SystemExit):
        watch.main(['--scenario', str(SCENARIO), '--output-root', str(tmp_path), '--once'])  # Nothing to watch.


@pytest.mark.skipif(TRACKERS['mpc'].unavailable() is not None, reason='OSQP not installed (pip install "raceplan[mpc]")')
def test_mpc_is_marked_as_also_choosing_acceleration_in_the_explorer(tmp_path):
    """MPC does not share the speed PID, so the run list, units and tracker-change text mark it."""
    from raceplan import experiment
    from raceplan.gui import run_compare
    from raceplan.gui.data import run_trackers
    output = tmp_path / 'comparison.csv'
    assert experiment.main([str(SCENARIO), '--planners', 'astar', '--trackers', 'pure_pursuit', 'mpc',
                            '--simulation-seeds', '0', '--output', str(output)]) == 0
    manifest = json.loads(output.with_name('comparison_manifest.json').read_text(encoding='utf-8'))
    assert manifest['trackers']['mpc']['joint_speed_control'] is True
    _, labels = run_trackers([manifest])
    assert labels == {'pure_pursuit': 'Pure Pursuit', 'mpc': 'MPC (조향+가속)'}
    meta = run_compare.run_meta([('case', manifest)], 1, None, None)
    assert [tracker['label'] for tracker in meta['trackers']] == ['Pure Pursuit', 'MPC (조향+가속)']
