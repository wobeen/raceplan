"""Tracker kinds selectable per run, and the factory the simulator uses."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from raceplan.common import Path, VehicleGeometry

from .pure_pursuit import PurePursuitConfig, PurePursuitController
from .steering import (
    AdaptivePurePursuitParams, LQRParams, LQRSteering, MPCParams, MPCTracker, PathTracker,
    PurePursuitSteering, RearWheelFeedbackParams, RearWheelFeedbackSteering, StanleyParams,
    StanleySteering, SteeringLaw, SteeringLawError, TrackerConfig, mpc_unavailable,
)

DEFAULT_TRACKER = "pure_pursuit"


@dataclass(frozen=True)
class TrackerSpec:
    kind: str
    label: str
    description: str
    params_type: type | None
    build: Callable[[Path, VehicleGeometry, TrackerConfig], object] | None
    unavailable: Callable[[], str | None] = lambda: None
    joint_speed: bool = False       # True when the tracker also chooses acceleration
    source: dict | None = None      # custom steering law file, sha256 and class


def _law(factory: Callable[[object], SteeringLaw]):
    def build(path, vehicle, config):
        return PathTracker(path, vehicle, config, factory(config.params))
    return build


TRACKERS: dict[str, TrackerSpec] = {
    spec.kind: spec for spec in (
        TrackerSpec("pure_pursuit", "Pure Pursuit", "고정 전방 주시점 기하 추종(기본)", None, None),
        TrackerSpec("stanley", "Stanley", "앞바퀴 기준 방향 오차 + 횡오차 보정", StanleyParams, _law(StanleySteering)),
        TrackerSpec("adaptive_pure_pursuit", "Adaptive Pure Pursuit", "속도에 비례하는 주시 거리",
                    AdaptivePurePursuitParams, _law(PurePursuitSteering)),
        TrackerSpec("rear_wheel_feedback", "Rear-wheel feedback", "후륜 기준 곡률 피드백",
                    RearWheelFeedbackParams, _law(RearWheelFeedbackSteering)),
        TrackerSpec("lqr", "LQR", "횡오차·방향 오차 모델의 이산 LQR", LQRParams, _law(LQRSteering)),
        TrackerSpec("mpc", "MPC", "조향·가속을 함께 정하는 제약 MPC(OSQP)", MPCParams, MPCTracker,
                    unavailable=mpc_unavailable, joint_speed=True),
    )
}


def tracker_options() -> list[dict]:
    """Kinds for user interfaces, with the reason when one cannot run here."""

    return [{"kind": spec.kind, "label": spec.label, "description": spec.description,
             "unavailable": spec.unavailable(), "joint_speed": spec.joint_speed}
            for spec in TRACKERS.values() if spec.source is None]


def register_custom_steering(kind: str, law_class: type[SteeringLaw], source: dict) -> None:
    """Make a user steering law selectable in this process under ``kind``."""

    if kind in TRACKERS and TRACKERS[kind].source is None:
        raise ValueError(f"tracker name {kind!r} is a built-in tracker")

    def build(path, vehicle, config):
        try:
            law = law_class()
            tracker = PathTracker(path, vehicle, config, law)
        except Exception as exc:
            raise SteeringLawError(str(exc)) from exc
        tracker.user_law = True
        return tracker

    TRACKERS[kind] = TrackerSpec(kind, kind, "사용자 조향 규칙", None, build, source=source)


def make_tracker(path: Path, vehicle: VehicleGeometry, config: PurePursuitConfig | TrackerConfig):
    """Build the per-path tracker for ``run_episode``; Pure Pursuit keeps its original class."""

    if isinstance(config, PurePursuitConfig):
        return PurePursuitController(path, vehicle, config)
    spec = TRACKERS.get(config.kind)
    if spec is None or spec.build is None:
        raise ValueError(f"unknown tracker kind: {config.kind!r}")
    reason = spec.unavailable()
    if reason:
        raise RuntimeError(reason)
    return spec.build(path, vehicle, config)
