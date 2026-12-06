"""Paired planner × simulation-seed experiments with separate artifacts."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
from collections.abc import Mapping, Sequence
from dataclasses import asdict, fields, is_dataclass
from math import isfinite
from pathlib import Path

import numpy as np

from raceplan.common import OccupancyGrid, inflate_obstacles, load_occupancy_map, load_scenario
from raceplan.controllers import DEFAULT_TRACKER, TRACKERS
from raceplan.controllers.steering import SteeringLawError
from raceplan.controllers.custom import load_custom_steering
from raceplan.defaults import (
    baseline_hybrid_astar, baseline_simulation_config,
    baseline_vehicle, tracker_config,
)
from raceplan.planners import AStarPlanner, DijkstraPlanner
from raceplan.planners.custom import load_custom_planner
from raceplan.planners.execution import (
    ERROR_MESSAGE_LIMIT, ERROR_TYPE_LIMIT, TRUNCATION_MARKER, describe_exception, plan_once,
)
from raceplan.simulator import NoiseConfig, run_episode

PLANNER_FACTORIES = {
    "dijkstra": DijkstraPlanner,
    "astar": AStarPlanner,
    "hybrid_astar": baseline_hybrid_astar,
}
FIELDS = (
    "episode_id", "plan_id", "scenario", "map_seed", "simulation_seed", "planner", "tracker",
    "planning_status", "path_cost_m", "expanded_nodes", "planning_time_ms",
    "simulation_status", "reached", "collision", "completion_time_s",
    "goal_distance_m", "tracking_rmse_m", "max_tracking_error_m",
    "steering_total_variation_rad", "steering_saturation_fraction",
    "runner_planning_time_ms", "planning_error_type", "planning_error_message", "planning_error_truncated",
    "planning_error_location", "tracker_error_type", "tracker_error_message", "tracker_error_truncated",
    "tracker_error_location",
)
TRACKER_ERROR_STATUS = "tracker_error"
TRAJECTORY_FIELDS = (
    "episode_id", "step", "time_s", "x_m", "y_m", "yaw_rad", "speed_mps",
    "acceleration_mps2", "steering_angle_rad", "tracking_error_m",
)
PATH_FIELDS = ("plan_id", "waypoint", "x_m", "y_m", "yaw_rad")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--output", type=Path, default=Path("results/raw/development.csv"))
    parser.add_argument("--inflation-radius", type=float, default=0.0)
    parser.add_argument("--planners", nargs="+", choices=tuple(PLANNER_FACTORIES),
                        default=list(PLANNER_FACTORIES))
    parser.add_argument("--custom-planner", action="append", default=[], metavar="FILE.py:CLASS",
                        help="load a trusted custom Planner; can be specified multiple times")
    parser.add_argument("--simulation-seeds", nargs="+", type=int,
                        help="Unique non-negative seeds; defaults to the scenario seed")
    parser.add_argument("--trackers", nargs="+", default=[DEFAULT_TRACKER], metavar="KIND",
                        help=f"tracker kinds to drive every plan with: {', '.join(TRACKERS)}")
    parser.add_argument("--tracker-config", type=Path, metavar="FILE.yaml",
                        help="YAML mapping tracker kind -> parameter overrides (not for pure_pursuit)")
    parser.add_argument("--custom-tracker", action="append", default=[], metavar="FILE.py:CLASS",
                        help="load a trusted custom SteeringLaw; can be specified multiple times")
    for field in fields(NoiseConfig):
        parser.add_argument("--" + field.name.replace("_", "-"), type=float, default=0.0)
    return parser


def load_tracker_overrides(path: Path | None) -> tuple[dict, str | None]:
    """Read ``{kind: {parameter: value}}``; returns the mapping and the file's sha256."""

    if path is None:
        return {}, None
    import yaml
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict) or not all(isinstance(value, dict) for value in data.values()):
        raise ValueError("tracker config must map tracker kind to a mapping of parameters")
    for kind in data:
        spec = TRACKERS.get(kind)
        if spec is None or spec.source is not None:
            raise ValueError(f"tracker config: unknown built-in tracker kind {kind!r}")
        if spec.params_type is None:
            raise ValueError(f"tracker config: {kind} has no adjustable parameters")
    return data, _sha256(path)


def build_tracker_configs(kinds: Sequence[str], overrides: Mapping) -> dict:
    """Validated settings per kind, in the given order."""

    configs = {}
    for kind in kinds:
        spec = TRACKERS.get(kind)
        if spec is None:
            raise ValueError(f"unknown tracker kind {kind!r}; choose from {', '.join(TRACKERS)}")
        reason = spec.unavailable()
        if reason:
            raise ValueError(f"tracker {kind}: {reason}")
        params = None
        if kind in overrides:
            try:
                params = spec.params_type(**overrides[kind])
            except TypeError as exc:
                raise ValueError(f"tracker config for {kind}: {exc}") from exc
        configs[kind] = tracker_config(kind, params)
    return configs


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _writer(stream, columns):
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    return writer


def _json_config(value, location: str, ancestors: frozenset[int] = frozenset()):
    """Snapshot JSON-compatible settings without silently dropping configuration."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not isfinite(value):
            raise ValueError(f'{location}: configuration numbers must be finite')
        return float(value)
    if id(value) in ancestors:
        raise ValueError(f'{location}: circular configuration is not supported')
    ancestors = ancestors | {id(value)}
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: _json_config(getattr(value, field.name), f'{location}.{field.name}', ancestors)
                for field in fields(value)}
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise ValueError(f'{location}: configuration mapping keys must be strings')
        return {key: _json_config(item, f'{location}[{key!r}]', ancestors)
                for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_config(item, f'{location}[{index}]', ancestors)
                for index, item in enumerate(value)]
    raise ValueError(f'{location}: unsupported configuration type {type(value).__name__}; '
                     'convert it to JSON-compatible values')


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    scenario = load_scenario(args.scenario)
    seeds = args.simulation_seeds if args.simulation_seeds is not None else [scenario.simulation_seed]
    if any(seed < 0 for seed in seeds) or len(set(seeds)) != len(seeds):
        parser.error("simulation seeds must be unique non-negative integers")
    if len(set(args.planners)) != len(args.planners):
        parser.error("planner names must be unique")
    noise = NoiseConfig(**{field.name: getattr(args, field.name) for field in fields(NoiseConfig)})
    metadata = load_occupancy_map(scenario.map_path)
    grid = inflate_obstacles(metadata.grid, args.inflation_radius)
    vehicle = baseline_vehicle()
    simulation_config = baseline_simulation_config()
    tracker_kinds = list(args.trackers)
    custom_tracker_sources = {}
    for spec in args.custom_tracker:
        try:
            name, source = load_custom_steering(spec)
        except (ValueError, TypeError, OSError) as exc:
            parser.error(str(exc))
        if name in tracker_kinds:
            parser.error(f'duplicate tracker name: {name}')
        tracker_kinds.append(name)
        custom_tracker_sources[name] = source
    if len(set(tracker_kinds)) != len(tracker_kinds):
        parser.error("tracker kinds must be unique")
    try:
        overrides, overrides_sha256 = load_tracker_overrides(args.tracker_config)
        tracker_configs = build_tracker_configs(tracker_kinds, overrides)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    single_tracker = len(tracker_configs) == 1
    planners = [PLANNER_FACTORIES[name]() for name in args.planners]
    custom_sources = {}
    for spec in args.custom_planner:
        try:
            custom, source = load_custom_planner(spec)
        except (ValueError, TypeError, OSError) as exc:
            parser.error(str(exc))
        if custom.name in {planner.name for planner in planners}:
            parser.error(f'duplicate planner name: {custom.name}')
        planners.append(custom)
        custom_sources[custom.name] = source
    output = args.output.resolve()
    trajectory_output = output.with_name(output.stem + "_trajectory.csv")
    path_output = output.with_name(output.stem + "_paths.csv")
    manifest_output = output.with_name(output.stem + "_manifest.json")
    outputs = (output, trajectory_output, path_output, manifest_output)
    if len(set(outputs)) != len(outputs):
        parser.error("output paths must be distinct")
    if any(path.exists() for path in outputs):
        parser.error("output artifacts already exist; choose a new --output filename")
    try:
        planner_metadata = {planner.name: {
            "class": f"{type(planner).__module__}.{type(planner).__qualname__}",
            "config": _json_config(getattr(planner, "config", {}), f'planner {planner.name!r} config'),
        } for planner in planners}
    except (ValueError, RecursionError) as exc:
        parser.error(f'invalid planner configuration: {exc}')
    try:
        tracker_metadata = {kind: {
            "label": TRACKERS[kind].label,
            "joint_speed_control": TRACKERS[kind].joint_speed,
            "config": _json_config(config, f'tracker {kind!r} config'),
        } for kind, config in tracker_configs.items()}
    except (ValueError, RecursionError) as exc:
        parser.error(f'invalid tracker configuration: {exc}')
    first_tracker = next(iter(tracker_configs.values()))
    manifest = {
        "schema_version": 1,
        "experiment_revision": 2,
        "status": "running",
        "scenario": {**asdict(scenario), "map_path": str(scenario.map_path)},
        "scenario_file": str(args.scenario.resolve()),
        "scenario_sha256": _sha256(args.scenario),
        "map_yaml_sha256": _sha256(metadata.yaml_path),
        "map_image": str(metadata.image_path),
        "map_image_sha256": _sha256(metadata.image_path),
        "map_source": metadata.source,
        "map_license": metadata.license,
        "map_seed_semantics": "provenance only for loaded maps; no map generation",
        "simulation_seeds": seeds,
        "noise": asdict(noise),
        "noise_model": "independent Gaussian; PCG64 SeedSequence.spawn(initial, steering, speed)",
        "vehicle": asdict(vehicle),
        "tracker": asdict(first_tracker),
        "tracker_kind": next(iter(tracker_configs)),
        "trackers": tracker_metadata,
        "custom_tracker_sources": custom_tracker_sources,
        "tracker_config_file": None if args.tracker_config is None else {
            "path": str(args.tracker_config.resolve()), "sha256": overrides_sha256},
        "tracker_note": "tracker/tracker_kind describe the first tracker; trackers lists every tracker driven with each plan. "
                        "All trackers except joint_speed_control ones share the speed PID, target speed and approach slow-down",
        "custom_tracker_error_policy": "an exception or non-finite steering from a custom SteeringLaw ends that episode as "
                                       "tracker_error with type/message/location; built-in tracker bugs still abort",
        "simulation": asdict(simulation_config),
        "inflation_radius_m": args.inflation_radius,
        "collision_grid": "shared inflated grid for planning and simulation",
        "planners": planner_metadata,
        "custom_planner_sources": custom_sources,
        "planning_repetitions": 1,
        "planning_note": "One plan per planner reused across seeds; times are not independent repeats",
        "planning_time_note": "planning_time_ms is planner-reported planning_time_s * 1000; blank when a custom call or result contract failed",
        "runner_planning_time_note": "runner_planning_time_ms is perf_counter wall time around one plan() call; excludes loading, grid copy, result validation and driving; reused across seeds, not independent repeats",
        "custom_planning_error_policy": "continue after custom plan Exception or invalid result data contract; record planning_error and type/message for every seed; imports/config, builtin bugs, KeyboardInterrupt and SystemExit still abort",
        "planning_error_diagnostic_limits": {"type_characters": ERROR_TYPE_LIMIT, "message_characters": ERROR_MESSAGE_LIMIT,
                                             "truncation": f"planning_error_truncated=True and {TRUNCATION_MARKER} suffix"},
        "planning_error_location_note": "planning_error_location is the deepest traceback frame in the user's code (outside RacePlan, the standard library and installed packages), formatted as Python prints it; blank when RacePlan raised the error",
        "path_cost_note": "path_cost_m is a legacy column name; cost units are planner-defined, not necessarily metres",
        "python": platform.python_version(),
        "numpy": np.__version__,
        "platform": platform.platform(),
        "source_sha256": {
            str(path.relative_to(Path(__file__).parent)): _sha256(path)
            for path in sorted(Path(__file__).parent.rglob("*.py"))
        },
        "artifacts": {"summary": output.name, "trajectory": trajectory_output.name,
                      "paths": path_output.name},
    }
    # Finish serialization before opening any artifact: invalid settings must not
    # leave an empty manifest or a result directory behind.
    try:
        manifest_json = json.dumps(manifest, indent=2, allow_nan=False)
    except (TypeError, ValueError) as exc:
        parser.error(f'manifest is not JSON-compatible: {exc}')
    output.parent.mkdir(parents=True, exist_ok=True)
    with manifest_output.open("x", encoding="utf-8") as stream:
        stream.write(manifest_json)
    with output.open("x", newline="", encoding="utf-8") as summary_stream, \
            trajectory_output.open("x", newline="", encoding="utf-8") as trajectory_stream, \
            path_output.open("x", newline="", encoding="utf-8") as path_stream:
        summary_writer = _writer(summary_stream, FIELDS)
        trajectory_writer = _writer(trajectory_stream, TRAJECTORY_FIELDS)
        path_writer = _writer(path_stream, PATH_FIELDS)
        for planner in planners:
            # A plugin can make its numpy array writable; keep simulation and other
            # planners independent even when an implementation edits its input.
            planning_grid = OccupancyGrid(grid.occupied, grid.resolution, grid.origin_x, grid.origin_y)
            plan_id = planner.name
            outcome = plan_once(planner, planning_grid, scenario.start, scenario.goal,
                                timeout_s=scenario.timeout_s, is_custom=plan_id in custom_sources)
            planned = outcome.result
            if planned.path is not None:
                for index, pose in enumerate(planned.path.poses):
                    path_writer.writerow(dict(zip(PATH_FIELDS, (plan_id, index, pose.x, pose.y, pose.yaw))))
            for kind, config in tracker_configs.items():
                for seed in seeds:
                    episode_id = f"{plan_id}:{seed}" if single_tracker else f"{plan_id}:{kind}:{seed}"
                    row = dict.fromkeys(FIELDS, "")
                    row.update(
                        episode_id=episode_id, plan_id=plan_id, scenario=scenario.name,
                        map_seed=scenario.map_seed, simulation_seed=seed, planner=plan_id, tracker=kind,
                        planning_status=planned.status.value,
                        path_cost_m="" if planned.path is None else planned.path.cost,
                        expanded_nodes=planned.expanded_nodes if outcome.reported_time_available else "",
                        planning_time_ms=planned.planning_time_s * 1000.0 if outcome.reported_time_available else "",
                        runner_planning_time_ms=outcome.runner_planning_time_ms,
                        planning_error_type=outcome.error_type, planning_error_message=outcome.error_message,
                        planning_error_truncated=outcome.error_truncated, planning_error_location=outcome.error_location,
                        simulation_status="not_run", reached=False, collision=False,
                    )
                    if planned.path is not None:
                        try:
                            simulation = run_episode(
                                grid, planned.path, scenario.goal, vehicle, config, simulation_config,
                                initial_pose=scenario.start, simulation_seed=seed, noise=noise,
                            )
                        except SteeringLawError as exc:
                            # Only a user steer()/constructor failure lands here; engine errors propagate.
                            cause = exc.__cause__ if exc.__cause__ is not None else exc
                            error_type, message, truncated, location = describe_exception(cause)
                            simulation = None
                            row.update(simulation_status=TRACKER_ERROR_STATUS, tracker_error_type=error_type,
                                       tracker_error_message=message, tracker_error_truncated=truncated,
                                       tracker_error_location=location)
                        if simulation is not None:
                            row.update(
                                simulation_status=simulation.status.value,
                                reached=simulation.reached, collision=simulation.collided,
                                completion_time_s=simulation.completion_time_s,
                                goal_distance_m=simulation.goal_distance,
                                tracking_rmse_m=simulation.tracking_rmse,
                                max_tracking_error_m=simulation.max_tracking_error,
                                steering_total_variation_rad=simulation.steering_total_variation,
                                steering_saturation_fraction=simulation.steering_saturation_fraction,
                            )
                            for step, sample in enumerate(simulation.samples):
                                pose = sample.state.pose
                                trajectory_writer.writerow(dict(zip(TRAJECTORY_FIELDS, (
                                    episode_id, step, sample.time_s, pose.x, pose.y, pose.yaw,
                                    sample.state.speed, sample.acceleration, sample.steering_angle,
                                    sample.tracking_error,
                                ))))
                    summary_writer.writerow(row)
                    summary_stream.flush()
                    trajectory_stream.flush()
                    path_stream.flush()
                    print(f"{episode_id}: plan={row['planning_status']} drive={row['simulation_status']}")
    manifest["status"] = "complete"
    manifest_output.write_text(json.dumps(manifest, indent=2, allow_nan=False), encoding="utf-8")
    print(f"summary={output}\ntrajectory={trajectory_output}\npaths={path_output}\nmanifest={manifest_output}")
    print("note=development settings; not an official benchmark")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
