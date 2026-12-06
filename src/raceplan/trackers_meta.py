"""Read tracker identity from saved batches, including pre-tracker (legacy) files."""
from __future__ import annotations

from collections.abc import Mapping

LEGACY_TRACKER = 'pure_pursuit'
LEGACY_TRACKER_LABEL = 'Pure Pursuit'


def manifest_trackers(manifest: Mapping) -> list[str]:
    """Ordered tracker kinds of a batch; legacy manifests drove pure pursuit only."""
    trackers = manifest.get('trackers')
    return list(trackers) if trackers else [LEGACY_TRACKER]


def tracker_labels(manifest: Mapping) -> dict[str, str]:
    """Display label per tracker kind, in manifest order."""
    trackers = manifest.get('trackers')
    if not trackers:
        return {LEGACY_TRACKER: LEGACY_TRACKER_LABEL}
    return {kind: (value or {}).get('label') or kind for kind, value in trackers.items()}


JOINT_CONTROL_MARK = ' (조향+가속)'
JOINT_CONTROL_MARK_EN = ' (steering+acceleration)'


def display_tracker_labels(manifest: Mapping, mark: str = JOINT_CONTROL_MARK) -> dict[str, str]:
    """Labels for people: a tracker that also chooses acceleration (MPC) is marked, since speed is not shared with the others."""
    trackers = manifest.get('trackers') or {}
    return {kind: label + (mark if (trackers.get(kind) or {}).get('joint_speed_control') else '')
            for kind, label in tracker_labels(manifest).items()}


def row_tracker(row: Mapping) -> str:
    """Tracker kind of a saved episode row; legacy rows have no tracker column."""
    return row.get('tracker') or LEGACY_TRACKER


def with_tracker(row: dict) -> dict:
    """The row itself, or for a legacy row a copy with ``tracker`` placed right after ``planner``."""
    if 'tracker' in row:
        return row
    result = {}
    for key, value in row.items():
        result[key] = value
        if key == 'planner':
            result['tracker'] = row_tracker(row)
    result.setdefault('tracker', row_tracker(row))
    return result


def unit_label(planner: str, tracker: str, labels: Mapping[str, str], multi: bool) -> str:
    """Display name of a comparison unit: the planner alone unless the run has several trackers."""
    return f'{planner} · {labels.get(tracker, tracker)}' if multi else planner
