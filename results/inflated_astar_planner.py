"""Grid A* on a planning-only inflated copy of the map (failure-rule held-out, step 2).

The radius is fixed before the held-out run.  At the 0.2 m map resolution any cell-centre
radius in [0.283, 0.4) m blocks exactly the eight neighbours of every occupied cell (0.283
is the diagonal centre distance); 0.29 m is chosen inside that range.  Every free cell
centre, and every segment between adjacent free cells, then keeps at least W/2 = 0.155 m
to the physical obstacles.  The inflated grid is used only for planning; the experiment
still drives and checks collisions on the physical map.
"""
from raceplan.common import OccupancyGrid, PlannerResult, Pose2D, inflate_obstacles
from raceplan.planners import AStarPlanner
from raceplan.planners.base import Planner

INFLATION_RADIUS_M = 0.29


class InflatedAStar(Planner):
    config = {'inflation_radius_m': INFLATION_RADIUS_M}

    @property
    def name(self) -> str:
        return 'astar_inflated'

    def plan(self, grid: OccupancyGrid, start: Pose2D, goal: Pose2D, *,
             timeout_s: float | None = None) -> PlannerResult:
        return AStarPlanner().plan(inflate_obstacles(grid, INFLATION_RADIUS_M), start, goal,
                                   timeout_s=timeout_s)
