"""Example user steering law for RacePlan (--custom-tracker examples/my_steering.py:MySteering).

Only the steering angle is yours: path progress, the approach slow-down and the speed PID are shared by every
tracker, so comparisons isolate the steering law. Loading this file executes it; only use files you trust.
"""

from math import atan2, cos, sin

from raceplan.controllers import SteeringLaw


class MySteering(SteeringLaw):
    name = 'my_steering'   # tracker name in results; must not clash with a built-in tracker

    def steer(self, pose, speed, state):
        # pose: rear-axle Pose2D(x, y, yaw) in m and rad; speed in m/s (0 at the start).
        # state.path / state.geometry / state.vehicle / state.nearest_index / state.max_steering_angle / state.dt
        # Return an angle in radians (clipped to state.max_steering_angle), or (angle, reference pose index).
        projection = state.geometry.project(pose.x, pose.y, state.nearest_index)
        # Aim 0.8 m ahead of the closest path point (a plain pure-pursuit variant).
        target_x = projection.x + 0.8 * cos(projection.heading)
        target_y = projection.y + 0.8 * sin(projection.heading)
        alpha = atan2(target_y - pose.y, target_x - pose.x) - pose.yaw
        return atan2(2.0 * state.vehicle.wheelbase * sin(alpha), 0.8)
