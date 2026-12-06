"""Swappable lateral steering laws on one shared longitudinal controller.

Every tracker except the joint MPC changes only how the steering angle is chosen.
Path progress, the approach slow-down and the speed PID are computed by
``PathTracker`` exactly like ``PurePursuitController`` so that comparisons
between trackers isolate the steering law.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from math import atan, atan2, cos, hypot, isfinite, sin, tan

from raceplan.common import Path, Pose2D, VehicleGeometry
from raceplan.planners.hybrid_primitives import normalize_angle

from .pid import PIDConfig, PIDController
from .pure_pursuit import ControlCommand, path_tracking_error


@dataclass(frozen=True, slots=True)
class TrackerConfig:
    """Shared longitudinal settings plus the steering law's own parameters."""

    kind: str
    target_speed: float
    max_steering_angle: float
    speed_pid: PIDConfig
    approach_distance: float | None = None
    approach_min_speed: float = 0.15
    params: object = None

    def __post_init__(self) -> None:
        if not isinstance(self.kind, str) or not self.kind:
            raise ValueError("tracker kind must be a non-empty string")
        if not all(isfinite(value) for value in (self.target_speed, self.max_steering_angle)):
            raise ValueError("tracker values must be finite")
        if self.target_speed <= 0 or self.max_steering_angle <= 0:
            raise ValueError("target speed and max steering angle must be positive")
        if self.approach_distance is not None and (
            not isfinite(self.approach_distance) or self.approach_distance <= 0
        ):
            raise ValueError("approach distance must be finite and positive")
        if not isfinite(self.approach_min_speed) or self.approach_min_speed <= 0 or (
            self.approach_distance is not None and self.approach_min_speed > self.target_speed
        ):
            raise ValueError("approach minimum speed must be in (0, target speed]")


@dataclass(frozen=True, slots=True)
class Projection:
    """Closest point on the path polyline with its local geometry."""

    index: int          # first pose of the closest segment
    x: float
    y: float
    heading: float      # segment direction, radians
    lateral: float      # signed distance of the query point, left of the path positive
    curvature: float    # signed path curvature near the projection, 1/m


class PathGeometry:
    """Precomputed arc length, segment headings and smoothed curvature of a path."""

    def __init__(self, path: Path, curvature_span: float = 0.3) -> None:
        poses = path.poses
        self.path = path
        self.poses = poses
        self.arc = [0.0] * len(poses)
        for i in range(1, len(poses)):
            a, b = poses[i - 1], poses[i]
            self.arc[i] = self.arc[i - 1] + hypot(b.x - a.x, b.y - a.y)
        self.length = self.arc[-1]
        # Heading of segment i (poses i -> i+1); zero-length segments inherit a neighbour.
        count = max(len(poses) - 1, 1)
        headings: list[float | None] = [None] * count
        for i in range(len(poses) - 1):
            a, b = poses[i], poses[i + 1]
            if hypot(b.x - a.x, b.y - a.y) > 1e-12:
                headings[i] = atan2(b.y - a.y, b.x - a.x)
        known = [h for h in headings if h is not None]
        fallback = known[0] if known else poses[0].yaw
        previous = fallback
        for i, heading in enumerate(headings):
            previous = heading if heading is not None else previous
            headings[i] = previous
        self.headings: list[float] = headings  # type: ignore[assignment]
        self.curvatures = [self._curvature(i, curvature_span) for i in range(len(poses))]

    def _curvature(self, i: int, span: float) -> float:
        """Signed Menger curvature through points about ``span`` metres before and after pose i."""

        if len(self.poses) < 3:
            return 0.0
        j = i
        while j > 0 and self.arc[i] - self.arc[j] < span:
            j -= 1
        k = i
        while k < len(self.poses) - 1 and self.arc[k] - self.arc[i] < span:
            k += 1
        if j == i or k == i:
            return 0.0
        a, b, c = self.poses[j], self.poses[i], self.poses[k]
        ab = hypot(b.x - a.x, b.y - a.y)
        bc = hypot(c.x - b.x, c.y - b.y)
        ac = hypot(c.x - a.x, c.y - a.y)
        if ab * bc * ac < 1e-12:
            return 0.0
        cross = (b.x - a.x) * (c.y - b.y) - (b.y - a.y) * (c.x - b.x)
        return 2.0 * cross / (ab * bc * ac)

    def project(self, x: float, y: float, start: int = 0) -> Projection:
        """Project a point onto segments from ``start`` (a pose index) to the end of the path."""

        poses = self.poses
        if len(poses) == 1:
            only = poses[0]
            return Projection(0, only.x, only.y, only.yaw, 0.0, 0.0)
        best = None
        for i in range(max(0, min(start, len(poses) - 2)), len(poses) - 1):
            a, b = poses[i], poses[i + 1]
            dx, dy = b.x - a.x, b.y - a.y
            squared = dx * dx + dy * dy
            t = 0.0 if squared == 0 else max(0.0, min(1.0, ((x - a.x) * dx + (y - a.y) * dy) / squared))
            px, py = a.x + t * dx, a.y + t * dy
            distance = hypot(x - px, y - py)
            if best is None or distance < best[0]:
                best = (distance, i, t, px, py)
        _, i, t, px, py = best
        heading = self.headings[i]
        lateral = cos(heading) * (y - py) - sin(heading) * (x - px)
        curvature = self.curvatures[i] + t * (self.curvatures[i + 1] - self.curvatures[i])
        return Projection(i, px, py, heading, lateral, curvature)


@dataclass(frozen=True, slots=True)
class PathState:
    """What a steering law may read each control step."""

    path: Path
    geometry: PathGeometry
    vehicle: VehicleGeometry
    nearest_index: int          # pose closest to the rear axle; never moves backwards
    max_steering_angle: float
    dt: float


class SteeringLaw(ABC):
    """Lateral control only: return a steering angle for the current pose.

    ``steer`` may return a float or ``(steering_angle, reference_index)``; the
    reference index (a path pose index) is recorded for diagnostics only.
    The result is clipped to the shared steering limit by ``PathTracker``.
    """

    def reset(self, path: Path, vehicle: VehicleGeometry) -> None:
        """Called once per path before the first ``steer`` call."""

    @abstractmethod
    def steer(self, pose: Pose2D, speed: float, state: PathState) -> float | tuple[float, int]:
        raise NotImplementedError


class SteeringLawError(RuntimeError):
    """A user steering law raised or returned an invalid angle; ``__cause__`` holds the original error."""


class SteeringOutputError(ValueError):
    """A steering law returned something that is not a finite angle."""


def _steering_output(value, nearest_index: int, path_length: int) -> tuple[float, int]:
    reference = nearest_index
    if isinstance(value, tuple):
        if len(value) != 2:
            raise SteeringOutputError("steer() must return an angle or (angle, reference_index)")
        value, reference = value
        if isinstance(reference, bool) or not isinstance(reference, int) or not 0 <= reference < path_length:
            raise SteeringOutputError("reference_index must be an int pose index of the path")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise SteeringOutputError(f"steer() must return a finite angle in radians, got {value!r}")
    return float(value), reference


class PathTracker:
    """Shared path progress, approach slow-down and speed PID around a steering law."""

    user_law = False  # True for user files: their steer() errors become SteeringLawError

    def __init__(self, path: Path, vehicle: VehicleGeometry, config: TrackerConfig, law: SteeringLaw) -> None:
        self.path = path
        self.vehicle = vehicle
        self.config = config
        self.law = law
        self.geometry = PathGeometry(path)
        self._speed_pid = PIDController(config.speed_pid)
        self._progress_index = 0
        self._remaining = [0.0] * len(path.poses)
        for i in range(len(path.poses) - 2, -1, -1):
            a, b = path.poses[i:i + 2]
            self._remaining[i] = self._remaining[i + 1] + hypot(b.x - a.x, b.y - a.y)
        law.reset(path, vehicle)

    def _nearest(self, pose: Pose2D) -> int:
        poses = self.path.poses
        nearest_index = min(
            range(self._progress_index, len(poses)),
            key=lambda index: hypot(poses[index].x - pose.x, poses[index].y - pose.y),
        )
        self._progress_index = nearest_index
        return nearest_index

    def reference_speed(self, pose: Pose2D, nearest_index: int) -> float:
        target_speed = self.config.target_speed
        if self.config.approach_distance is not None:
            poses = self.path.poses
            remaining = self._remaining[nearest_index] + hypot(
                poses[nearest_index].x - pose.x, poses[nearest_index].y - pose.y
            )
            target_speed = min(target_speed, max(
                self.config.approach_min_speed,
                target_speed * remaining / self.config.approach_distance,
            ))
        return target_speed

    def _state(self, nearest_index: int, dt: float) -> PathState:
        return PathState(self.path, self.geometry, self.vehicle, nearest_index,
                         self.config.max_steering_angle, dt)

    def command(self, pose: Pose2D, speed: float, dt: float) -> ControlCommand:
        nearest_index = self._nearest(pose)
        try:
            steering, reference = _steering_output(
                self.law.steer(pose, speed, self._state(nearest_index, dt)), nearest_index, len(self.path.poses))
        except Exception as exc:
            if not self.user_law:
                raise
            raise SteeringLawError(str(exc)) from exc
        steering = max(-self.config.max_steering_angle, min(self.config.max_steering_angle, steering))
        acceleration = self._speed_pid.update(self.reference_speed(pose, nearest_index), speed, dt)
        return ControlCommand(
            acceleration=acceleration,
            steering_angle=steering,
            target_index=reference,
            tracking_error=path_tracking_error(self.path, pose),
        )


# --- Built-in steering laws -------------------------------------------------


@dataclass(frozen=True, slots=True)
class PurePursuitParams:
    lookahead_distance: float = 0.8

    def __post_init__(self) -> None:
        if not isfinite(self.lookahead_distance) or self.lookahead_distance <= 0:
            raise ValueError("lookahead_distance must be finite and positive")


@dataclass(frozen=True, slots=True)
class AdaptivePurePursuitParams:
    """Lookahead = clamp(min_lookahead + lookahead_gain * speed, min_lookahead, max_lookahead)."""

    min_lookahead: float = 0.4
    lookahead_gain: float = 0.3
    max_lookahead: float = 1.0

    def __post_init__(self) -> None:
        values = (self.min_lookahead, self.lookahead_gain, self.max_lookahead)
        if not all(isfinite(value) for value in values):
            raise ValueError("adaptive Pure Pursuit values must be finite")
        if self.min_lookahead <= 0 or self.lookahead_gain < 0 or self.max_lookahead < self.min_lookahead:
            raise ValueError("need 0 < min_lookahead <= max_lookahead and lookahead_gain >= 0")


class PurePursuitSteering(SteeringLaw):
    """Pure Pursuit (Coulter 1992), identical geometry to ``PurePursuitController``."""

    def __init__(self, params: PurePursuitParams | AdaptivePurePursuitParams) -> None:
        self.params = params

    def lookahead(self, speed: float) -> float:
        params = self.params
        if isinstance(params, AdaptivePurePursuitParams):
            return min(params.max_lookahead, max(params.min_lookahead,
                                                 params.min_lookahead + params.lookahead_gain * max(speed, 0.0)))
        return params.lookahead_distance

    def steer(self, pose, speed, state):
        poses = state.path.poses
        nearest_index = state.nearest_index
        lookahead = self.lookahead(speed)
        target_index = nearest_index
        distance_along = hypot(poses[nearest_index].x - pose.x, poses[nearest_index].y - pose.y)
        while target_index < len(poses) - 1 and distance_along < lookahead:
            first = poses[target_index]
            target_index += 1
            second = poses[target_index]
            distance_along += hypot(second.x - first.x, second.y - first.y)
        target = poses[target_index]
        target_distance = hypot(target.x - pose.x, target.y - pose.y)
        alpha = normalize_angle(atan2(target.y - pose.y, target.x - pose.x) - pose.yaw)
        steering = atan2(2.0 * state.vehicle.wheelbase * sin(alpha), max(target_distance, 1e-9))
        return steering, target_index


@dataclass(frozen=True, slots=True)
class StanleyParams:
    """delta = heading error + atan(gain * e / (softening_speed + v)) at the front axle."""

    gain: float = 2.0
    softening_speed: float = 0.2

    def __post_init__(self) -> None:
        if not (isfinite(self.gain) and isfinite(self.softening_speed)):
            raise ValueError("Stanley values must be finite")
        if self.gain <= 0 or self.softening_speed <= 0:
            raise ValueError("Stanley gain and softening_speed must be positive")


class StanleySteering(SteeringLaw):
    """Stanley front-axle tracking (Hoffmann et al., ACC 2007)."""

    def __init__(self, params: StanleyParams) -> None:
        self.params = params

    def steer(self, pose, speed, state):
        wheelbase = state.vehicle.wheelbase
        front_x = pose.x + wheelbase * cos(pose.yaw)
        front_y = pose.y + wheelbase * sin(pose.yaw)
        projection = state.geometry.project(front_x, front_y, state.nearest_index)
        heading_error = normalize_angle(projection.heading - pose.yaw)
        # A vehicle left of the path (lateral > 0) steers right; softening keeps v = 0 finite.
        correction = atan2(-self.params.gain * projection.lateral,
                           self.params.softening_speed + max(speed, 0.0))
        return heading_error + correction, min(projection.index + 1, len(state.path.poses) - 1)


@dataclass(frozen=True, slots=True)
class RearWheelFeedbackParams:
    """Curvature command kappa*cos(th)/(1-kappa*e) - heading_gain*th - lateral_gain*sinc(th)*e."""

    heading_gain: float = 4.0
    lateral_gain: float = 8.0

    def __post_init__(self) -> None:
        if not (isfinite(self.heading_gain) and isfinite(self.lateral_gain)):
            raise ValueError("rear-wheel feedback values must be finite")
        if self.heading_gain <= 0 or self.lateral_gain <= 0:
            raise ValueError("rear-wheel feedback gains must be positive")


class RearWheelFeedbackSteering(SteeringLaw):
    """Rear-wheel position feedback (Samson; survey: Paden et al., IEEE T-IV 2016)."""

    def __init__(self, params: RearWheelFeedbackParams) -> None:
        self.params = params

    def steer(self, pose, speed, state):
        projection = state.geometry.project(pose.x, pose.y, max(state.nearest_index - 1, 0))
        heading_error = normalize_angle(pose.yaw - projection.heading)
        lateral = projection.lateral
        kappa = projection.curvature
        sinc = 1.0 if abs(heading_error) < 1e-9 else sin(heading_error) / heading_error
        # Bound the Frenet singularity 1 - kappa * e near tight inner offsets.
        denominator = max(1.0 - kappa * lateral, 0.1)
        curvature = (kappa * cos(heading_error) / denominator
                     - self.params.heading_gain * heading_error
                     - self.params.lateral_gain * sinc * lateral)
        return atan(state.vehicle.wheelbase * curvature), projection.index


@dataclass(frozen=True, slots=True)
class LQRParams:
    """Discrete LQR on the kinematic error model [lateral, heading] with curvature feedforward."""

    lateral_weight: float = 16.0
    heading_weight: float = 0.5
    steering_weight: float = 1.0
    min_speed: float = 0.2

    def __post_init__(self) -> None:
        values = (self.lateral_weight, self.heading_weight, self.steering_weight, self.min_speed)
        if not all(isfinite(value) for value in values):
            raise ValueError("LQR values must be finite")
        if self.lateral_weight < 0 or self.heading_weight < 0 or self.steering_weight <= 0 or self.min_speed <= 0:
            raise ValueError("LQR weights must be non-negative, steering_weight and min_speed positive")


def discrete_lqr_gain(speed: float, dt: float, wheelbase: float, params: LQRParams) -> tuple[float, float]:
    """Riccati iteration for A=[[1, v dt],[0, 1]], B=[[0],[v dt / L]] in plain floats."""

    a12 = speed * dt
    b2 = speed * dt / wheelbase
    q1, q2, r = params.lateral_weight, params.heading_weight, params.steering_weight
    p11, p12, p22 = q1, 0.0, q2
    k1 = k2 = 0.0
    for _ in range(10000):
        # K = (R + B'PB)^-1 B'PA ; B'P = b2*[p12, p22]
        denominator = r + b2 * b2 * p22
        k1 = b2 * p12 / denominator
        k2 = b2 * (p12 * a12 + p22) / denominator
        # A - BK = [[1, a12], [-b2 k1, 1 - b2 k2]]
        c21, c22 = -b2 * k1, 1.0 - b2 * k2
        # P' = Q + A' P (A - BK)
        pa11 = p11 + p12 * c21
        pa12 = p11 * a12 + p12 * c22
        pa21 = p12 + p22 * c21
        pa22 = p12 * a12 + p22 * c22
        n11 = q1 + pa11
        n12 = pa12
        n22 = q2 + a12 * pa12 + pa22
        n12 = 0.5 * (n12 + (a12 * pa11 + pa21))
        converged = max(abs(n11 - p11), abs(n12 - p12), abs(n22 - p22)) < 1e-10 * max(1.0, abs(n11), abs(n22))
        p11, p12, p22 = n11, n12, n22
        if converged:
            break
    return k1, k2


class LQRSteering(SteeringLaw):
    """Lateral LQR (Snider 2009; Paden et al. 2016) linearised at the current speed."""

    def __init__(self, params: LQRParams) -> None:
        self.params = params
        self._gains: dict[tuple[float, float], tuple[float, float]] = {}

    def steer(self, pose, speed, state):
        projection = state.geometry.project(pose.x, pose.y, max(state.nearest_index - 1, 0))
        lateral = projection.lateral
        heading_error = normalize_angle(pose.yaw - projection.heading)
        linear_speed = round(max(speed, self.params.min_speed), 3)
        key = (linear_speed, state.dt)
        gains = self._gains.get(key)
        if gains is None:
            gains = self._gains[key] = discrete_lqr_gain(linear_speed, state.dt, state.vehicle.wheelbase, self.params)
        feedforward = atan(state.vehicle.wheelbase * projection.curvature)
        return feedforward - gains[0] * lateral - gains[1] * heading_error, projection.index


@dataclass(frozen=True, slots=True)
class MPCParams:
    """Joint steering and acceleration MPC on the linearised kinematic error model."""

    horizon_steps: int = 12
    step_s: float = 0.1
    lateral_weight: float = 8.0
    heading_weight: float = 2.0
    speed_weight: float = 1.0
    steering_weight: float = 0.5
    acceleration_weight: float = 0.1
    steering_rate_weight: float = 0.5
    min_speed: float = 0.2

    def __post_init__(self) -> None:
        if isinstance(self.horizon_steps, bool) or not isinstance(self.horizon_steps, int) or not 1 <= self.horizon_steps <= 100:
            raise ValueError("horizon_steps must be an int in [1, 100]")
        values = (self.step_s, self.lateral_weight, self.heading_weight, self.speed_weight,
                  self.steering_weight, self.acceleration_weight, self.steering_rate_weight, self.min_speed)
        if not all(isfinite(value) for value in values):
            raise ValueError("MPC values must be finite")
        if self.step_s <= 0 or self.min_speed <= 0:
            raise ValueError("MPC step_s and min_speed must be positive")
        if min(values[1:7]) < 0 or self.steering_weight + self.steering_rate_weight <= 0 or self.acceleration_weight <= 0:
            raise ValueError("MPC weights must be non-negative with positive input weights")


def mpc_unavailable() -> str | None:
    """Why MPC cannot run here, or None. A broken install must disable MPC, not crash every tracker listing."""
    try:
        import osqp  # noqa: F401
        import scipy.sparse  # noqa: F401
    except ImportError:
        return "MPC needs the optional QP solver: pip install \"raceplan[mpc]\""
    except Exception as exc:  # e.g. osqp raises RuntimeError when no compiled backend loads
        return f"MPC's QP solver (osqp) failed to load: {type(exc).__name__}: {exc}"
    return None


class MPCTracker(PathTracker):
    """Constrained MPC choosing steering and acceleration together (OSQP QP solver).

    State x = [lateral error, heading error, speed - reference speed]; inputs
    u = [steering - curvature feedforward, acceleration]. The reference speed is
    the same shared profile (target speed, approach slow-down) every other tracker
    follows; only how it is tracked differs. Bounds: the shared steering limit and
    the speed PID's acceleration limits.
    """

    def __init__(self, path, vehicle, config: TrackerConfig) -> None:
        reason = mpc_unavailable()
        if reason:
            raise RuntimeError(reason)
        super().__init__(path, vehicle, config, _NoSteering())
        self.params: MPCParams = config.params
        self._solver = None
        self._previous_steering = 0.0
        self.last_solver_status: str | None = None

    def _matrices(self, speed: float):
        import numpy as np
        p = self.params
        n, h, L = 3, p.horizon_steps, self.vehicle.wheelbase
        a = np.array([[1.0, speed * p.step_s, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
        b = np.array([[0.0, 0.0], [speed * p.step_s / L, 0.0], [0.0, p.step_s]])
        q = np.diag([p.lateral_weight, p.heading_weight, p.speed_weight])
        r = np.diag([p.steering_weight, p.acceleration_weight])
        # Condensed prediction X = Sx x0 + Su U.
        sx = np.zeros((n * h, n))
        su = np.zeros((n * h, 2 * h))
        power = np.eye(n)
        for k in range(h):
            power = a @ power
            sx[n * k:n * k + n] = power
            for j in range(k + 1):
                su[n * k:n * k + n, 2 * j:2 * j + 2] = np.linalg.matrix_power(a, k - j) @ b
        qbar = np.kron(np.eye(h), q)
        rbar = np.kron(np.eye(h), r)
        # Steering-rate penalty on consecutive absolute steering angles (feedforward cancels).
        d = np.zeros((h, 2 * h))
        for k in range(h):
            d[k, 2 * k] = 1.0
            if k:
                d[k, 2 * (k - 1)] = -1.0
        hessian = su.T @ qbar @ su + rbar + p.steering_rate_weight * d.T @ d
        return sx, su, qbar, d, hessian

    def command(self, pose, speed, dt):
        import numpy as np
        import osqp
        from scipy import sparse

        p = self.params
        nearest_index = self._nearest(pose)
        reference_speed = self.reference_speed(pose, nearest_index)
        projection = self.geometry.project(pose.x, pose.y, max(nearest_index - 1, 0))
        x0 = np.array([projection.lateral, normalize_angle(pose.yaw - projection.heading), speed - reference_speed])
        feedforward = atan(self.vehicle.wheelbase * projection.curvature)
        linear_speed = max(speed, p.min_speed)
        sx, su, qbar, d, hessian = self._matrices(linear_speed)
        h = p.horizon_steps
        gradient = su.T @ qbar @ (sx @ x0)
        # Rate penalty: first move relative to the previously applied steering.
        first = np.zeros(h)
        first[0] = feedforward - self._previous_steering
        gradient += p.steering_rate_weight * d.T @ first
        limit = self.config.max_steering_angle
        lower = np.empty(2 * h)
        upper = np.empty(2 * h)
        lower[0::2], upper[0::2] = -limit - feedforward, limit - feedforward
        lower[1::2], upper[1::2] = self.config.speed_pid.output_min, self.config.speed_pid.output_max
        size = 2 * h
        upper_rows, upper_cols = np.triu_indices(size)
        # OSQP stores P as upper-triangular CSC: column by column, rows 0..column.
        order = np.lexsort((upper_rows, upper_cols))
        values = hessian[upper_rows[order], upper_cols[order]]
        if self._solver is None:
            self._solver = osqp.OSQP()
            self._solver.setup(P=sparse.csc_matrix(np.triu(np.ones((size, size)))), q=gradient,
                               A=sparse.identity(size, format="csc"), l=lower, u=upper,
                               verbose=False, eps_abs=1e-7, eps_rel=1e-7, polishing=False, max_iter=20000,
                               warm_starting=True)
        self._solver.update(Px=values, q=gradient, l=lower, u=upper)
        result = self._solver.solve(raise_error=False)
        solution = result.x
        solved = result.info.status_val in (osqp.SolverStatus.OSQP_SOLVED, osqp.SolverStatus.OSQP_SOLVED_INACCURATE)
        self.last_solver_status = result.info.status
        if not solved or solution is None or not np.all(np.isfinite(solution)):
            # No trustworthy plan: hold the curvature feed-forward and brake as hard as the speed PID may.
            steering_offset, acceleration = 0.0, self.config.speed_pid.output_min
        else:
            steering_offset, acceleration = float(solution[0]), float(solution[1])
        steering = max(-limit, min(limit, feedforward + steering_offset))
        acceleration = max(self.config.speed_pid.output_min, min(self.config.speed_pid.output_max, acceleration))
        self._previous_steering = steering
        return ControlCommand(
            acceleration=acceleration,
            steering_angle=steering,
            target_index=projection.index,
            tracking_error=path_tracking_error(self.path, pose),
        )


class _NoSteering(SteeringLaw):
    def steer(self, pose, speed, state):  # pragma: no cover - MPCTracker overrides command()
        raise AssertionError("MPCTracker computes steering itself")
