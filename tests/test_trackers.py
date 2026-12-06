"""Selectable trackers: default behaviour unchanged, shared speed control, steering laws."""

import csv
import json
from dataclasses import replace
from math import cos, hypot, isfinite, pi, sin
from pathlib import Path

import pytest

from raceplan import experiment
from raceplan.common import OccupancyGrid, Path as PlannedPath, Pose2D
from raceplan.controllers import PathTracker, PurePursuitController, TRACKERS, make_tracker
from raceplan.controllers.steering import (
    LQRParams, LQRSteering, PathGeometry, PurePursuitParams, PurePursuitSteering, RearWheelFeedbackSteering,
    StanleyParams, StanleySteering, discrete_lqr_gain, mpc_unavailable,
)
from raceplan.defaults import baseline_simulation_config, baseline_tracker_config, baseline_vehicle, tracker_config
from raceplan.simulator import run_episode

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = json.loads((ROOT / 'tests' / 'data' / 'default_tracker_golden.json').read_text(encoding='utf-8'))
DETERMINISTIC = ('planning_status', 'simulation_status', 'reached', 'collision', 'path_cost_m', 'expanded_nodes')
NUMERIC = ('completion_time_s', 'goal_distance_m', 'tracking_rmse_m', 'max_tracking_error_m',
           'steering_total_variation_rad', 'steering_saturation_fraction')


def _run(tmp_path, *extra):
    output = tmp_path / 'comparison.csv'
    assert experiment.main(['scenarios/demo.yaml', '--simulation-seeds', '0', '1', '2', '--output', str(output),
                            *extra]) == 0
    rows = list(csv.DictReader(output.open(encoding='utf-8')))
    traces = {}
    for row in csv.DictReader(output.with_name('comparison_trajectory.csv').open(encoding='utf-8')):
        traces.setdefault(row['episode_id'], []).append(row)
    manifest = json.loads(output.with_name('comparison_manifest.json').read_text(encoding='utf-8'))
    return rows, traces, manifest


def _close(a, b):
    if a == b:
        return True
    return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(b)))


def test_default_run_matches_pre_tracker_golden(tmp_path, monkeypatch):
    """Deterministic columns and trajectories equal the main-branch output before trackers existed.

    Planning-time columns (wall clock) and the manifest (source hashes) are intentionally not compared.
    """
    monkeypatch.chdir(ROOT)
    rows, traces, manifest = _run(tmp_path)
    assert {row['episode_id'] for row in rows} == set(GOLDEN)
    for row in rows:
        expected = GOLDEN[row['episode_id']]
        assert row['tracker'] == 'pure_pursuit'
        for name in DETERMINISTIC:
            assert row[name] == expected[name], (row['episode_id'], name)
        for name in NUMERIC:
            assert _close(row[name], expected[name]), (row['episode_id'], name)
        trace = traces.get(row['episode_id'], [])
        assert len(trace) == expected['samples']
        if trace:
            final = [float(trace[-1][k]) for k in ('x_m', 'y_m', 'yaw_rad', 'speed_mps')]
            assert all(_close(a, b) for a, b in zip(final, expected['final']))
            assert _close(sum(float(s['steering_angle_rad']) for s in trace), expected['sum_steering'])
            assert _close(sum(float(s['x_m']) for s in trace), expected['sum_x'])
    assert manifest['tracker'] == json.loads(json.dumps(
        __import__('dataclasses').asdict(baseline_tracker_config())))
    assert manifest['tracker_kind'] == 'pure_pursuit'


def _l_path():
    poses = [Pose2D(0.1 * i, 0.0, 0.0) for i in range(30)]
    poses += [Pose2D(2.9, 0.1 * i, pi / 2) for i in range(1, 30)]
    return PlannedPath(tuple(poses), 5.8)


def test_shared_longitudinal_tracker_equals_pure_pursuit_controller():
    """PathTracker + Pure Pursuit steering reproduces the original controller command for command."""
    path = _l_path()
    vehicle = baseline_vehicle()
    baseline = baseline_tracker_config()
    config = tracker_config('stanley')
    original = PurePursuitController(path, vehicle, baseline)
    shared = PathTracker(path, vehicle, config, PurePursuitSteering(PurePursuitParams(baseline.lookahead_distance)))
    pose, speed = Pose2D(-0.2, 0.15, 0.1), 0.0
    for step in range(120):
        a = original.command(pose, speed, 0.05)
        b = shared.command(pose, speed, 0.05)
        assert a == b, step
        speed = max(0.0, speed + a.acceleration * 0.05)
        yaw = pose.yaw + speed / vehicle.wheelbase * __import__('math').tan(a.steering_angle) * 0.05
        pose = Pose2D(pose.x + speed * cos(yaw) * 0.05, pose.y + speed * sin(yaw) * 0.05, yaw)


def _straight(length=6.0):
    return PlannedPath(tuple(Pose2D(0.1 * i, 0.0, 0.0) for i in range(int(length / 0.1) + 1)), length)


def _arc(radius=2.0, sweep=pi):
    count = int(radius * sweep / 0.05)
    poses = tuple(Pose2D(radius * sin(sweep * i / count), radius - radius * cos(sweep * i / count), sweep * i / count)
                  for i in range(count + 1))
    return PlannedPath(poses, radius * sweep)


def _free_grid():
    import numpy as np
    # x in [-2, 10) m, y in [-3, 7) m: room for the 6 m line and the 2 m-radius half circle.
    return OccupancyGrid(np.zeros((200, 240), dtype=bool), 0.05, -2.0, -3.0)


LAWS = [kind for kind in TRACKERS if kind != 'pure_pursuit' and not (kind == 'mpc' and mpc_unavailable())]


@pytest.mark.parametrize('kind', LAWS)
def test_standstill_start_gives_finite_bounded_steering(kind):
    path = _straight()
    tracker = make_tracker(path, baseline_vehicle(), tracker_config(kind))
    command = tracker.command(Pose2D(0.0, 0.3, 0.2), 0.0, 0.05)
    assert isfinite(command.steering_angle) and isfinite(command.acceleration)
    assert abs(command.steering_angle) <= baseline_tracker_config().max_steering_angle + 1e-12
    # Left of the path and pointing further left: every law steers right.
    assert command.steering_angle < 0


@pytest.mark.parametrize('kind', LAWS)
def test_converges_to_straight_line_and_tracks_arc(kind):
    vehicle = baseline_vehicle()
    simulation = replace(baseline_simulation_config(), max_time_s=20.0)
    straight = run_episode(_free_grid(), _straight(), Pose2D(6.0, 0.0), vehicle, tracker_config(kind), simulation,
                           initial_pose=Pose2D(0.0, 0.3, 0.0))
    assert straight.reached
    assert straight.samples[-1].tracking_error < 0.05
    arc = run_episode(_free_grid(), _arc(), Pose2D(0.0, 4.0), vehicle, tracker_config(kind), simulation)
    assert arc.reached
    assert arc.max_tracking_error < 0.25


@pytest.mark.parametrize('kind', LAWS)
def test_same_seed_same_trajectory(kind):
    vehicle = baseline_vehicle()
    from raceplan.simulator import NoiseConfig
    noise = NoiseConfig(initial_position_std_m=0.05, steering_std_rad=0.02)
    runs = [run_episode(_free_grid(), _arc(), Pose2D(0.0, 4.0), vehicle, tracker_config(kind),
                        baseline_simulation_config(), simulation_seed=7, noise=noise) for _ in range(2)]
    assert runs[0].samples == runs[1].samples


def test_path_geometry_signs():
    geometry = PathGeometry(_arc(radius=2.0, sweep=pi / 2))
    projection = geometry.project(1.0, 0.5)
    assert projection.curvature == pytest.approx(0.5, rel=0.05)  # left turn: positive curvature
    assert geometry.project(0.0, 0.2).lateral > 0                  # left of the start heading


def test_lqr_gain_is_stabilising():
    k1, k2 = discrete_lqr_gain(0.8, 0.05, 0.33, LQRParams())
    a12, b2 = 0.8 * 0.05, 0.8 * 0.05 / 0.33
    # Closed loop [[1, a12], [-b2 k1, 1 - b2 k2]] has spectral radius below one.
    trace, det = 2 - b2 * k2, (1 - b2 * k2) + a12 * b2 * k1
    disc = trace * trace - 4 * det
    import cmath
    roots = [(trace + cmath.sqrt(disc)) / 2, (trace - cmath.sqrt(disc)) / 2]
    assert max(abs(r) for r in roots) < 1


def test_stanley_softening_keeps_zero_speed_finite():
    law = StanleySteering(StanleyParams(gain=2.0, softening_speed=0.5))
    tracker = PathTracker(_straight(), baseline_vehicle(), tracker_config('stanley'), law)
    command = tracker.command(Pose2D(0.0, -0.4, 0.0), 0.0, 0.05)
    assert 0 < command.steering_angle <= 0.45


def test_rear_wheel_feedback_and_lqr_follow_curvature_feedforward():
    vehicle = baseline_vehicle()
    path = _arc(radius=2.0)
    on_path = path.poses[20]
    for law in (RearWheelFeedbackSteering(TRACKERS['rear_wheel_feedback'].params_type()), LQRSteering(LQRParams())):
        tracker = PathTracker(path, vehicle, tracker_config('lqr'), law)
        tracker._progress_index = 20
        steering = tracker.command(on_path, 0.8, 0.05).steering_angle
        assert steering == pytest.approx(__import__('math').atan(vehicle.wheelbase / 2.0), abs=0.03)


def test_unknown_tracker_is_rejected(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    with pytest.raises(SystemExit):
        experiment.main(['scenarios/demo.yaml', '--output', str(tmp_path / 'c.csv'), '--trackers', 'nope'])
    assert not (tmp_path / 'c.csv').exists()


def test_tracker_combinations_share_one_plan(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    rows, traces, manifest = _run(tmp_path, '--planners', 'astar', '--trackers', 'pure_pursuit', 'stanley')
    assert [(row['planner'], row['tracker'], row['simulation_seed']) for row in rows] == [
        ('astar', kind, str(seed)) for kind in ('pure_pursuit', 'stanley') for seed in (0, 1, 2)]
    assert len({row['episode_id'] for row in rows}) == 6
    assert {row['plan_id'] for row in rows} == {'astar'}
    assert list(manifest['trackers']) == ['pure_pursuit', 'stanley']
    # The pure_pursuit rows equal the default single-tracker run.
    for row in rows[:3]:
        golden = GOLDEN[f"astar:{row['simulation_seed']}"]
        assert _close(row['tracking_rmse_m'], golden['tracking_rmse_m'])


def test_tracker_config_file_overrides_parameters(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    config = tmp_path / 'trackers.yaml'
    config.write_text('stanley:\n  gain: 2.5\n', encoding='utf-8')
    _, _, manifest = _run(tmp_path, '--planners', 'astar', '--trackers', 'stanley', '--tracker-config', str(config))
    assert manifest['trackers']['stanley']['config']['params']['gain'] == 2.5
    assert manifest['tracker_config_file']['sha256']
    bad = tmp_path / 'bad.yaml'
    bad.write_text('stanley:\n  gian: 2.5\n', encoding='utf-8')
    with pytest.raises(SystemExit):
        experiment.main(['scenarios/demo.yaml', '--output', str(tmp_path / 'x' / 'c.csv'),
                         '--trackers', 'stanley', '--tracker-config', str(bad)])


CUSTOM_LAW = '''
from raceplan.controllers import SteeringLaw

class Zero(SteeringLaw):
    name = "zero_steer"
    def steer(self, pose, speed, state):
        return 0.0

class Broken(SteeringLaw):
    name = "broken_steer"
    def steer(self, pose, speed, state):
        raise RuntimeError("boom")
'''


def test_custom_steering_law_runs_and_errors_are_isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    law = tmp_path / 'law.py'
    law.write_text(CUSTOM_LAW, encoding='utf-8')
    rows, _, manifest = _run(tmp_path, '--planners', 'astar', '--custom-tracker', f'{law}:Zero',
                             '--custom-tracker', f'{law}:Broken')
    by_tracker = {}
    for row in rows:
        by_tracker.setdefault(row['tracker'], []).append(row)
    assert set(by_tracker) == {'pure_pursuit', 'zero_steer', 'broken_steer'}
    assert all(row['simulation_status'] != 'tracker_error' for row in by_tracker['zero_steer'])
    broken = by_tracker['broken_steer']
    assert all(row['simulation_status'] == 'tracker_error' for row in broken)
    assert broken[0]['tracker_error_type'] == 'RuntimeError' and broken[0]['tracker_error_message'] == 'boom'
    assert broken[0]['tracker_error_location'].startswith(f'File "{law}", line ')
    assert manifest['custom_tracker_sources']['zero_steer']['sha256']


@pytest.mark.skipif(mpc_unavailable() is not None, reason='OSQP not installed (pip install "raceplan[mpc]")')
def test_mpc_ignores_a_finite_solution_the_solver_did_not_solve():
    """A max-iteration result may still carry a finite x; the tracker must not apply it."""
    from types import SimpleNamespace
    import osqp
    path = _straight()
    tracker = make_tracker(path, baseline_vehicle(), tracker_config('mpc'))
    pose = Pose2D(0.0, 0.3, 0.2)
    tracker.command(pose, 0.5, 0.05)  # sets up the solver
    bogus = SimpleNamespace(x=__import__('numpy').full(2 * tracker.params.horizon_steps, 0.4),
                            info=SimpleNamespace(status_val=osqp.SolverStatus.OSQP_MAX_ITER_REACHED,
                                                 status='maximum iterations reached'))
    tracker._solver.solve = lambda **_: bogus
    command = tracker.command(pose, 0.5, 0.05)
    assert command.acceleration == tracker.config.speed_pid.output_min
    assert command.steering_angle == pytest.approx(0.0, abs=1e-9)  # straight path: feed-forward is zero
    assert tracker.last_solver_status == 'maximum iterations reached'


def test_a_broken_osqp_install_disables_mpc_instead_of_crashing(monkeypatch):
    """In a frozen build osqp raised RuntimeError('No algebra backend available!') on import; listings must survive."""
    import builtins
    import sys
    from raceplan.controllers import tracker_options
    real_import = builtins.__import__

    def broken(name, *args, **kwargs):
        if name == 'osqp':
            raise RuntimeError('No algebra backend available!')
        return real_import(name, *args, **kwargs)

    monkeypatch.delitem(sys.modules, 'osqp', raising=False)
    monkeypatch.setattr(builtins, '__import__', broken)
    reason = mpc_unavailable()
    assert reason is not None and 'No algebra backend available!' in reason
    options = {option['kind']: option for option in tracker_options()}
    assert options['mpc']['unavailable'] == reason and options['stanley']['unavailable'] is None
