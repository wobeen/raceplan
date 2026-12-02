"""Replay paths frozen before driving (failure-rule held-out, step 2).

The held-out runner plans every query once, computes the frozen rule's predictions
from those exact paths and commits them before any episode is driven.  The drive
phase then loads these classes through ``--custom-planner`` so the experiment drives
exactly the predicted paths instead of re-planning.  The case file is passed in the
``RACEPLAN_REPLAY_FILE`` environment variable; the recorded start and goal must match
the query, otherwise the replay raises (the experiment records a planning_error and
the runner aborts on the mismatch).
"""
import json
import os

from raceplan.common import OccupancyGrid, Path, PlannerResult, PlannerStatus, Pose2D
from raceplan.planners.base import Planner

ENVIRONMENT = 'RACEPLAN_REPLAY_FILE'


class _Replay(Planner):
    planner_name = ''

    @property
    def name(self) -> str:
        return self.planner_name

    def plan(self, grid: OccupancyGrid, start: Pose2D, goal: Pose2D, *,
             timeout_s: float | None = None) -> PlannerResult:
        with open(os.environ[ENVIRONMENT], encoding='utf-8') as stream:
            case = json.load(stream)
        if case['start'] != [start.x, start.y, start.yaw] or case['goal'] != [goal.x, goal.y, goal.yaw]:
            raise ValueError('replay file does not belong to this query')
        recorded = case['plans'][self.planner_name]
        status = PlannerStatus(recorded['status'])
        path = (Path(tuple(Pose2D(*pose) for pose in recorded['poses']), recorded['cost'])
                if status is PlannerStatus.SUCCESS else None)
        return PlannerResult(status, path, recorded['expanded_nodes'], recorded['planning_time_s'],
                             {'replayed': True, **recorded['metadata']})


class ReplayInflatedAStar(_Replay):
    planner_name = 'astar_inflated'


class ReplayHybridAStar(_Replay):
    planner_name = 'hybrid_astar'


class ReplaySmoothed(_Replay):
    planner_name = 'smoothed_low_clearance'
