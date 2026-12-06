"""Timed plan calls and data-contract validation for the development runner."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import isfinite
from numbers import Integral, Real
import os
import site
import sys
import sysconfig
from time import perf_counter
import traceback

from raceplan.common import Path, PlannerResult, PlannerStatus, Pose2D

ERROR_TYPE_LIMIT = 128
ERROR_MESSAGE_LIMIT = 4096
TRUNCATION_MARKER = '... [truncated]'
ERROR_LOCATION_LIMIT = 1024


def _number(value, location, *, non_negative=False):
    if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value):
        raise ValueError(f'{location} must be a finite real number')
    if non_negative and value < 0:
        raise ValueError(f'{location} must be non-negative')
    return float(value)


def validate_result(result):
    """Validate values, not safety or optimality; snapshot mutable path sequences."""
    if not isinstance(result, PlannerResult):
        raise TypeError('plan must return raceplan.common.PlannerResult')
    if not isinstance(result.status, PlannerStatus):
        raise TypeError('result.status must be PlannerStatus')
    if (isinstance(result.expanded_nodes, bool) or not isinstance(result.expanded_nodes, Integral)
            or result.expanded_nodes < 0):
        raise ValueError('result.expanded_nodes must be a non-negative integer')
    reported_time = _number(result.planning_time_s, 'result.planning_time_s', non_negative=True)
    if not isfinite(reported_time * 1000.0):
        raise ValueError('result.planning_time_s must convert to finite milliseconds')
    if not isinstance(result.metadata, Mapping):
        raise TypeError('result.metadata must be a mapping')
    path = None
    if result.status is PlannerStatus.SUCCESS:
        if not isinstance(result.path, Path):
            raise TypeError('successful result.path must be raceplan.common.Path')
        if (not isinstance(result.path.poses, Sequence) or isinstance(result.path.poses, (str, bytes))
                or not result.path.poses):
            raise TypeError('path.poses must be a non-empty sequence of Pose2D')
        cost = _number(result.path.cost, 'path.cost', non_negative=True)
        poses = []
        for index, pose in enumerate(result.path.poses):
            if not isinstance(pose, Pose2D):
                raise TypeError(f'path.poses[{index}] must be Pose2D')
            poses.append(Pose2D(*(_number(getattr(pose, field), f'path.poses[{index}].{field}')
                                  for field in ('x', 'y', 'yaw'))))
        path = Path(tuple(poses), cost)
    elif result.path is not None:
        raise ValueError('failed planning result cannot contain a path')
    return PlannerResult(result.status, path, int(result.expanded_nodes), reported_time, dict(result.metadata))


@dataclass(frozen=True)
class PlanningOutcome:
    result: PlannerResult
    runner_planning_time_ms: float
    error_type: str = ''
    error_message: str = ''
    reported_time_available: bool = True
    error_truncated: bool = False
    error_location: str = ''


def _diagnostic(text, limit):
    truncated = len(text) > limit
    if truncated:
        text = text[:limit - len(TRUNCATION_MARKER)] + TRUNCATION_MARKER
    return text.encode('utf-8', errors='replace').decode('utf-8'), truncated


def _outside(filename, roots):
    try:
        resolved = os.path.realpath(filename)
    except (OSError, ValueError):
        return False
    return not any(resolved == root or resolved.startswith(root + os.sep) for root in roots)


def error_location(exc):
    """Where in the user's code the exception came from, as Python prints it: 'File "<path>", line N, in <name>'.

    The deepest traceback frame outside RacePlan itself, the standard library and installed packages; '' when the
    error was raised by RacePlan (for example a result contract check) or no such frame exists."""
    paths = sysconfig.get_paths()
    candidates = [os.path.dirname(os.path.dirname(__file__)), getattr(sys, '_MEIPASS', ''),
                  *(paths.get(name, '') for name in ('stdlib', 'platstdlib', 'purelib', 'platlib'))]
    try:
        candidates.append(site.getusersitepackages())
    except AttributeError:  # Some embedded interpreters ship a reduced site module.
        pass
    roots = {os.path.realpath(path) for path in candidates if path}
    frames = [frame for frame in traceback.extract_tb(exc.__traceback__)
              if frame.filename and os.path.isabs(frame.filename) and _outside(frame.filename, roots)]
    if not frames:
        return ''
    frame = frames[-1]
    return _diagnostic(f'File "{frame.filename}", line {frame.lineno}, in {frame.name}', ERROR_LOCATION_LIMIT)[0]


def describe_exception(exc):
    """``(type, message, truncated, location)`` bounded for CSV diagnostics."""
    try:
        message = str(exc)
    except Exception:
        message = '<exception message unavailable>'
    # Bound new CSV fields below csv's default limit; preserve short message text.
    message, message_truncated = _diagnostic(message, ERROR_MESSAGE_LIMIT)
    error_type, type_truncated = _diagnostic(type(exc).__name__, ERROR_TYPE_LIMIT)
    return error_type, message, message_truncated or type_truncated, error_location(exc)


def _failure(exc, elapsed_ms):
    error_type, message, truncated, location = describe_exception(exc)
    return PlanningOutcome(PlannerResult(PlannerStatus.ERROR), elapsed_ms, error_type, message,
                           reported_time_available=False, error_truncated=truncated, error_location=location)


def plan_once(planner, grid, start, goal, *, timeout_s, is_custom):
    """Time only plan(); custom call/contract errors continue, builtin bugs propagate."""
    started = perf_counter()
    try:
        raw = planner.plan(grid, start, goal, timeout_s=timeout_s)
    except Exception as exc:
        elapsed_ms = (perf_counter() - started) * 1000.0
        if not is_custom:
            raise
        return _failure(exc, elapsed_ms)
    elapsed_ms = (perf_counter() - started) * 1000.0
    try:
        result = validate_result(raw)
    except Exception as exc:
        if not is_custom:
            raise
        return _failure(exc, elapsed_ms)
    if result.status is PlannerStatus.ERROR:
        return PlanningOutcome(result, elapsed_ms, 'PlannerReportedError', 'planner returned planning_error')
    return PlanningOutcome(result, elapsed_ms)
