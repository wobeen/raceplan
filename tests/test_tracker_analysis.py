import csv
import json
from pathlib import Path

from PIL import Image
import yaml

from raceplan import analyze, custom_report, experiment, report, suite, workflow

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = ROOT / 'scenarios/demo.yaml'
BROKEN_LAW = '''
from raceplan.controllers import SteeringLaw

class Broken(SteeringLaw):
    name = "broken_steer"
    def steer(self, pose, speed, state):
        raise RuntimeError("boom")
'''


def read_csv(path):
    with path.open(newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def test_two_tracker_workflow_analysis_and_reports(tmp_path):
    source = tmp_path / 'run'
    assert workflow.main([str(SCENARIO), '--output-dir', str(source), '--planners', 'astar', 'dijkstra',
                          '--trackers', 'pure_pursuit', 'stanley', '--simulation-seeds', '0', '1']) == 0
    status = json.loads((source / 'workflow.json').read_text(encoding='utf-8'))
    arguments = status['phases']['experiment']['arguments']
    trackers_at = arguments.index('--trackers')
    assert arguments[trackers_at + 1:trackers_at + 3] == ['pure_pursuit', 'stanley']
    assert '--baseline-tracker=pure_pursuit' in status['phases']['analysis']['arguments']
    analysis = json.loads((source / 'analysis/analysis.json').read_text(encoding='utf-8'))
    assert analysis['analysis_schema_version'] == 3
    assert analysis['trackers'] == ['pure_pursuit', 'stanley'] and analysis['baseline_tracker'] == 'pure_pursuit'
    episodes = read_csv(source / 'analysis/episodes.csv')
    assert list(episodes[0])[list(episodes[0]).index('planner') + 1] == 'tracker'
    planners = read_csv(source / 'analysis/planners.csv')
    assert list(planners[0])[:2] == ['planner', 'tracker']
    assert {(row['planner'], row['tracker']) for row in planners} == {
        (p, t) for p in ('astar', 'dijkstra') for t in ('pure_pursuit', 'stanley')}
    assert all(row['tracker_errors'] == '0' and row['episodes'] == '2' for row in planners)
    pairs = read_csv(source / 'analysis/paired.csv')
    assert list(pairs[0])[:6] == ['planner', 'tracker', 'baseline', 'baseline_tracker', 'pairing', 'simulation_seed']
    by_pairing = {kind: [row for row in pairs if row['pairing'] == kind] for kind in ('planner', 'tracker')}
    assert len(pairs) == 8 and len(by_pairing['planner']) == len(by_pairing['tracker']) == 4
    assert all(row['planner'] == 'dijkstra' and row['baseline'] == 'astar' and row['tracker'] == row['baseline_tracker']
               for row in by_pairing['planner'])
    assert all(row['tracker'] == 'stanley' and row['baseline_tracker'] == 'pure_pursuit'
               and row['planner'] == row['baseline'] for row in by_pairing['tracker'])
    with Image.open(source / 'comparison.png') as rendered:
        assert rendered.size == (1200, 125 + 370 * 4)
    output = tmp_path / 'report'
    assert report.main([str(source), '--output-dir', str(output)]) == 0
    page = (output / 'index.html').read_text(encoding='utf-8')
    assert '<th>Tracker</th>' in page and '<th>Pairing</th>' in page and 'astar · Stanley' in page
    selections = json.loads((output / 'provenance.json').read_text())['representatives']
    assert {row['tracker'] for row in selections} == {'pure_pursuit', 'stanley'}


def test_reports_mark_mpc_as_choosing_acceleration_too(tmp_path):
    import pytest
    from raceplan.controllers import TRACKERS
    if TRACKERS['mpc'].unavailable():
        pytest.skip('OSQP not installed (pip install "raceplan[mpc]")')
    source = tmp_path / 'run'
    assert workflow.main([str(SCENARIO), '--output-dir', str(source), '--planners', 'astar',
                          '--trackers', 'pure_pursuit', 'mpc', '--simulation-seeds', '0']) == 0
    output = tmp_path / 'report'
    assert report.main([str(source), '--output-dir', str(output)]) == 0
    page = (output / 'index.html').read_text(encoding='utf-8')
    assert 'astar · MPC (steering+acceleration)' in page
    assert 'Pure Pursuit (steering+acceleration)' not in page


def test_suite_runs_every_tracker_with_relative_tracker_config(tmp_path):
    (tmp_path / 'trackers.yaml').write_text('stanley:\n  gain: 2.5\n', encoding='utf-8')
    config = {'version': 1, 'planners': ['astar'], 'simulation_seeds': [0, 1],
              'trackers': ['pure_pursuit', 'stanley'], 'tracker_config': 'trackers.yaml',
              'baseline_tracker': 'stanley', 'cases': [{'id': 'demo', 'scenario': str(SCENARIO)}]}
    path = tmp_path / 'suite.yaml'
    path.write_text(yaml.safe_dump(config), encoding='utf-8')
    output = tmp_path / 'suite'
    assert suite.main([str(path), '--output-dir', str(output)]) == 0
    state = json.loads((output / 'suite.json').read_text())
    assert state['coverage']['expected_episode_count'] == state['coverage']['included_episode_count'] == 4
    manifest = json.loads((output / 'cases/demo/comparison_manifest.json').read_text())
    assert manifest['trackers']['stanley']['config']['params']['gain'] == 2.5
    episodes = read_csv(output / 'episodes.csv')
    assert len(episodes) == len({row['episode_key'] for row in episodes}) == 4
    pairs = read_csv(output / 'paired.csv')
    assert len(pairs) == 2 and all(row['pairing'] == 'tracker' and row['baseline_tracker'] == 'stanley' for row in pairs)
    summary = read_csv(output / 'summary.csv')
    assert list(summary[0])[:2] == ['planner', 'tracker']
    assert {row['tracker'] for row in summary} == {'pure_pursuit', 'stanley'}
    assert all(row['episodes_recorded'] == '2' and row['planning_calls'] == '1' for row in summary)
    assert report.main([str(output), '--output-dir', str(tmp_path / 'report')]) == 0


def test_tracker_error_episode_is_analyzed_and_reported(tmp_path, monkeypatch):
    law = tmp_path / 'law.py'
    law.write_text(BROKEN_LAW, encoding='utf-8')
    source = tmp_path / 'run'
    assert workflow.main([str(SCENARIO), '--output-dir', str(source), '--planners', 'astar',
                          '--custom-tracker', f'{law}:Broken', '--simulation-seeds', '0']) == 0
    episodes = {row['tracker']: row for row in read_csv(source / 'analysis/episodes.csv')}
    assert episodes['broken_steer']['failure_class'] == 'tracker_error'
    assert episodes['broken_steer']['driving_min_sampled_clearance_m'] == ''
    planners = {row['tracker']: row for row in read_csv(source / 'analysis/planners.csv')}
    assert planners['broken_steer']['tracker_errors'] == '1' and planners['broken_steer']['planning_failures'] == '0'
    assert planners['pure_pursuit']['tracker_errors'] == '0'
    pair = read_csv(source / 'analysis/paired.csv')[0]
    assert pair['pairing'] == 'tracker' and pair['both_driven'] == 'False' and pair['delta_tracking_rmse_m'] == ''
    output = tmp_path / 'report'
    assert report.main([str(source), '--output-dir', str(output)]) == 0
    page = (output / 'index.html').read_text(encoding='utf-8')
    assert 'RuntimeError: boom' in page and 'No driving: tracker error' in page


def test_legacy_batch_without_tracker_columns_analyzes_and_renders(tmp_path):
    source = tmp_path / 'legacy'
    summary = source / 'comparison.csv'
    assert experiment.main([str(SCENARIO), '--output', str(summary), '--planners', 'astar', 'dijkstra',
                            '--simulation-seeds', '0']) == 0
    rows = read_csv(summary)
    columns = [key for key in rows[0] if key != 'tracker' and not key.startswith('tracker_error')]
    with summary.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
    manifest_path = source / 'comparison_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    for key in ('trackers', 'tracker_kind', 'custom_tracker_sources', 'tracker_config_file'):
        manifest.pop(key)
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    assert analyze.main([str(summary), '--baseline', 'astar', '--output-dir', str(source / 'analysis')]) == 0
    episodes = read_csv(source / 'analysis/episodes.csv')
    assert all(row['tracker'] == 'pure_pursuit' for row in episodes)
    pairs = read_csv(source / 'analysis/paired.csv')
    assert len(pairs) == 1 and pairs[0]['pairing'] == 'planner'
    assert custom_report.main([str(summary), '--output', str(tmp_path / 'legacy.png')]) == 0
    assert report.main([str(source), '--output-dir', str(tmp_path / 'report')]) == 0
    page = (tmp_path / 'report/index.html').read_text(encoding='utf-8')
    assert '<th>Tracker</th>' not in page
