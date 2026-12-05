"""Vehicle-normalized map difficulty of one saved case, computed from its saved inputs only.

The explorer never plans or simulates the compared planners; this module only measures the free space between the
saved scenario start and goal on the saved map (re-verified against the sha256 recorded in the case manifest) and
relates it to the saved vehicle geometry and steering limit.

Method (grid level, cell-centre resolution):
- clearance: exact distance from each cell centre to the nearest occupied cell square or the map edge
  (raceplan.common.planning_space.center_clearance).
- bottleneck: the widest 8-connected route from the start cell to the goal cell (maximin of 2 x clearance, no diagonal
  squeeze between touching obstacles). Measured at cell centres, so it may understate the true continuous gap by up
  to about one cell.
- reference path: the shortest 8-connected route through cells whose clearance is at least half the vehicle width
  (the body fits sideways, length and heading ignored); when no such route exists, the shortest route through any free
  cell, flagged in ``reference.kind``. The route is then shortened by line of sight: straight legs keep at least half
  the vehicle width (free cells only, in the fallback) from obstacles at samples every quarter cell.
- required curvature: at each corner of the shortened route, the gentlest arc tangent to both legs whose tangent
  points stay within half of each leg (the whole leg for the first and last one); the largest 1/radius over corners.
  Start and goal headings are ignored. Compared with the vehicle's max curvature tan(max steering) / wheelbase.

Display levels are heuristic thresholds for reading the page, not research results and not validated predictors of
planner failure:
- bottleneck_width_m, bottleneck_vehicle_ratio (bottleneck / vehicle width): easy >= 3, normal >= 1.5, else hard.
- min_side_margin_m (minimum clearance over the grid route's cell centres, start and goal points, minus half the
  vehicle width), judged in vehicle widths:
  easy >= 1, normal >= 0.25, else hard.
- curvature_ratio (required / vehicle max curvature): easy <= 0.5, normal <= 1, else hard.
- detour_ratio (reference path length / straight start-goal distance): easy <= 1.2, normal <= 1.6, else hard.
- occupancy_fraction (occupied cells / all cells, map border included): easy <= 0.15, normal <= 0.35, else hard.
A metric that cannot be computed (no route) has value None and level hard.
"""
from __future__ import annotations

from collections import OrderedDict
from hashlib import sha256
from heapq import heappop, heappush
from math import atan2, ceil, hypot, pi, tan
from pathlib import Path
from threading import Lock

import numpy as np
import yaml

from raceplan.common.map_io import load_occupancy_map
from raceplan.common.planning_space import center_clearance
from raceplan.gui.data import UnknownItem
from raceplan.planners._grid_search import _neighbours

CACHE_SIZE = 32
_cache = OrderedDict()
_cache_lock = Lock()

METHOD = ('Grid clearance at cell centres; bottleneck = widest 8-connected start-goal route; reference = shortest '
          'route where the vehicle width fits, shortened by line of sight; curvature = gentlest tangent arc per corner. '
          'Levels are heuristic display thresholds, not research results.')


def _level(value, easy, normal, higher_is_easier):
    if value is None:
        return 'hard'
    if higher_is_easier:
        return 'easy' if value >= easy else 'normal' if value >= normal else 'hard'
    return 'easy' if value <= easy else 'normal' if value <= normal else 'hard'


def _metric(key, label_ko, value, unit, note, level):
    return {'key': key, 'label_ko': label_ko, 'value': None if value is None else round(float(value), 4),
            'unit': unit, 'note': note, 'level': level}


def _widest(grid, clearance, first, last):
    """Maximin clearance over 8-connected routes from first to last; None when last is unreachable."""
    best = {first: float(clearance[first])}
    queue = [(-best[first], first)]
    while queue:
        negative, cell = heappop(queue)
        value = -negative
        if value != best[cell]:
            continue
        if cell == last:
            return value
        for other, _ in _neighbours(grid, cell):
            score = min(value, float(clearance[other]))
            if score > best.get(other, -1.0):
                best[other] = score
                heappush(queue, (-score, other))
    return None


def _shortest(grid, allowed, first, last):
    """Shortest 8-connected cell route through allowed cells (endpoints always allowed), or None."""
    goal = grid.grid_to_world(last)
    cost, came_from = {first: 0.0}, {}
    queue = [(0.0, 0.0, first)]
    while queue:
        _, spent, cell = heappop(queue)
        if spent != cost[cell]:
            continue
        if cell == last:
            route = [cell]
            while route[-1] in came_from:
                route.append(came_from[route[-1]])
            return route[::-1]
        for other, step in _neighbours(grid, cell):
            if not (allowed[other] or other == last):
                continue
            total = spent + step
            if total < cost.get(other, float('inf')):
                cost[other], came_from[other] = total, cell
                point = grid.grid_to_world(other)
                heappush(queue, (total + hypot(goal.x - point.x, goal.y - point.y), total, other))
    return None


def _point_clearance(grid, clearance, x, y, need):
    """Distance from (x, y) to the nearest occupied cell square or map edge, exact below need (else >= need).
    Cheap bound first (clearance is 1-Lipschitz from the cell centre); exact local search only when it is not enough."""
    cell = grid.world_to_grid(x, y)
    if not grid.contains(cell) or grid.occupied[cell]:
        return -1.0
    centre = grid.grid_to_world(cell)
    bound = float(clearance[cell]) - hypot(x - centre.x, y - centre.y)
    if bound >= need:
        return bound
    res, ox, oy = grid.resolution, grid.origin_x, grid.origin_y
    best = min(x - ox, y - oy, ox + grid.width * res - x, oy + grid.height * res - y)
    c0, c1 = max(0, int((x - need - ox) // res)), min(grid.width - 1, int((x + need - ox) // res))
    r0, r1 = max(0, int((y - need - oy) // res)), min(grid.height - 1, int((y + need - oy) // res))
    rows, columns = np.nonzero(grid.occupied[r0:r1 + 1, c0:c1 + 1])
    if rows.size:
        left, bottom = ox + (columns + c0) * res, oy + (rows + r0) * res
        dx = np.maximum(0.0, np.maximum(left - x, x - left - res))
        dy = np.maximum(0.0, np.maximum(bottom - y, y - bottom - res))
        best = min(best, float(np.hypot(dx, dy).min()))
    return best


def _visible(grid, clearance, need, a, b):
    """Straight segment a-b keeps at least need from obstacles at samples every quarter cell; a segment that touches
    a start or goal closer than need may stay as close as that endpoint."""
    need = min(need, _point_clearance(grid, clearance, *a, need), _point_clearance(grid, clearance, *b, need))
    if need < 0:
        return False
    steps = max(1, ceil(hypot(b[0] - a[0], b[1] - a[1]) / (grid.resolution / 4)))
    return all(_point_clearance(grid, clearance, a[0] + (b[0] - a[0]) * index / steps,
                                a[1] + (b[1] - a[1]) * index / steps, need) >= need for index in range(1, steps))


def _shorten(grid, clearance, need, points):
    """Line-of-sight shortening: from each kept point, jump to a far visible point (galloping then bisection, so
    a few checks per corner; visibility is not monotone along the route, so this need not be the farthest)."""
    kept, index, last = [points[0]], 0, len(points) - 1
    while index < last:
        good, step = index + 1, 1
        while good < last and _visible(grid, clearance, need, points[index], points[min(last, index + 2 * step)]):
            good, step = min(last, index + 2 * step), step * 2
        bad = min(last, index + 2 * step) if good < last else good
        while bad - good > 1:
            middle = (good + bad) // 2
            if _visible(grid, clearance, need, points[index], points[middle]):
                good = middle
            else:
                bad = middle
        kept.append(points[good])
        index = good
    return kept


def _required_curvature(points):
    """Largest 1/radius over corners of the arc tangent to both legs within the available leg share."""
    legs = [hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:])]
    worst = 0.0
    for corner in range(1, len(points) - 1):
        before, here, after = points[corner - 1], points[corner], points[corner + 1]
        turn = abs((atan2(after[1] - here[1], after[0] - here[0]) - atan2(here[1] - before[1], here[0] - before[0])
                    + pi) % (2 * pi) - pi)
        if turn < 1e-9:
            continue
        share = min(legs[corner - 1] if corner == 1 else legs[corner - 1] / 2,
                    legs[corner] if corner == len(points) - 2 else legs[corner] / 2)
        worst = max(worst, tan(min(turn, pi - 1e-6) / 2) / share)
    return worst


def _verified_map(manifest):
    """The case's map, refused unless its yaml and image bytes still match the sha256 the run recorded. The bytes are
    checked before parsing, so a changed file reads as changed rather than as a parse error."""
    config_path = Path(manifest['scenario']['map_path'])
    if sha256(config_path.read_bytes()).hexdigest() != manifest['map_yaml_sha256']:
        raise ValueError(f'map input hash changed: {config_path.name}')
    config = yaml.safe_load(config_path.read_text(encoding='utf-8'))
    image = config.get('image') if isinstance(config, dict) else None
    if not isinstance(image, str):
        raise ValueError(f'saved map has no image: {config_path.name}')
    image_path = (config_path.parent / str(image)).resolve()  # As raceplan.common.map_io resolves it.
    if sha256(image_path.read_bytes()).hexdigest() != manifest['map_image_sha256']:
        raise ValueError(f'map input hash changed: {image_path.name}')
    return load_occupancy_map(config_path)


def _vehicle(manifest):
    saved = manifest['vehicle']
    steering = float(manifest['simulation']['max_steering_angle'])
    wheelbase, width, length = float(saved['wheelbase']), float(saved['width']), float(saved['length'])
    if not (0 < steering < pi / 2) or wheelbase <= 0 or width <= 0 or length <= 0:
        raise ValueError('saved vehicle geometry or steering limit is not usable')
    radius = wheelbase / tan(steering)
    return {'width_m': width, 'length_m': length, 'wheelbase_m': wheelbase, 'max_steering_angle_rad': steering,
            'min_turning_radius_m': round(radius, 4), 'max_curvature_per_m': round(1 / radius, 4)}


def _compute(grid, start, goal, vehicle):
    first, last = grid.world_to_grid(*start), grid.world_to_grid(*goal)
    for name, cell in (('start', first), ('goal', last)):
        if not grid.is_free(cell):
            raise ValueError(f'saved scenario {name} is not on a free map cell')
    clearance = center_clearance(grid)
    free = ~grid.occupied
    width = vehicle['width_m']
    widest = _widest(grid, np.where(free, clearance, 0.0), first, last)
    bottleneck = None if widest is None else 2 * widest
    far = (grid.width + grid.height) * grid.resolution  # Large enough that the endpoint clearances below are exact.
    ends = (_point_clearance(grid, clearance, *start, far), _point_clearance(grid, clearance, *goal, far))
    kind, need = 'vehicle_width', width / 2
    # The route search always admits its endpoints, so a width-qualified route also needs the vehicle to fit at both ends.
    route = _shortest(grid, free & (clearance >= need), first, last) if min(ends) >= need else None
    if route is None:
        kind, need = 'free_cells', 0.0
        route = _shortest(grid, free, first, last)
    if route is None:
        kind = 'none'
    points, length, margin, curvature = [], None, None, None
    if route is not None:
        points = _shorten(grid, clearance, need,
                          [start] + [(p.x, p.y) for p in map(grid.grid_to_world, route[1:-1])] + [goal])
        length = sum(hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:]))
        margin = min(*ends, *(float(clearance[cell]) for cell in route[1:-1])) - width / 2
        curvature = _required_curvature(points)
    direct = hypot(goal[0] - start[0], goal[1] - start[1])
    detour = length / direct if length is not None and direct > 0 else None
    ratio = None if bottleneck is None else bottleneck / width
    curvature_ratio = None if curvature is None else curvature * vehicle['wheelbase_m'] / tan(vehicle['max_steering_angle_rad'])
    occupancy = float(grid.occupied.mean())
    no_route = 'no start-goal route on the map'
    metrics = [
        _metric('bottleneck_width_m', '병목 폭', bottleneck, 'm',
                'Narrowest free width on the widest start-goal route (2 x cell-centre clearance)' if bottleneck is not None
                else no_route, _level(ratio, 3, 1.5, True)),
        _metric('bottleneck_vehicle_ratio', '병목 폭 / 차폭', ratio, '배',
                'How many vehicle widths fit through the bottleneck' if ratio is not None else no_route,
                _level(ratio, 3, 1.5, True)),
        _metric('min_side_margin_m', '최소 측면 여유', margin, 'm',
                f'Minimum clearance along the grid reference route minus half the vehicle width (reference: {kind})'
                if margin is not None else no_route, _level(None if margin is None else margin / width, 1, 0.25, True)),
        _metric('required_curvature_per_m', '필요 곡률', curvature, '1/m',
                f'Gentlest tangent arc at the sharpest reference-path corner; vehicle max '
                f'{vehicle["max_curvature_per_m"]} 1/m' if curvature is not None else no_route,
                _level(curvature_ratio, 0.5, 1, False)),
        _metric('curvature_ratio', '필요 곡률 / 최대 곡률', curvature_ratio, '배',
                'Above 1: the reference corners are tighter than the vehicle can steer' if curvature_ratio is not None
                else no_route, _level(curvature_ratio, 0.5, 1, False)),
        _metric('detour_ratio', '우회 비율', detour, '배',
                f'Reference path length / straight start-goal distance ({round(direct, 4)} m)' if detour is not None
                else no_route if length is None else 'start and goal coincide', _level(detour, 1.2, 1.6, False)),
        _metric('occupancy_fraction', '점유율', occupancy, '비율', 'Occupied cells / all cells, map border included',
                _level(occupancy, 0.15, 0.35, False)),
    ]
    reference = {'kind': kind, 'length_m': None if length is None else round(length, 4),
                 'points': [[round(x, 4), round(y, 4)] for x, y in points]}
    return metrics, reference


def case_difficulty(explorer, run_id, case_id):
    """Difficulty metrics of one completed case of a saved run (see the module docstring for method and levels).

    Unknown run or case raises UnknownItem; a damaged record or a map whose bytes no longer match the recorded sha256
    raises ValueError (or KeyError/TypeError for missing manifest fields)."""
    entry = explorer._loaded(run_id)
    if case_id not in entry['cases']:
        raise UnknownItem(f'unknown case: {case_id}')
    manifest = entry['cases'][case_id]['manifest']
    scenario = manifest['scenario']
    start = (float(scenario['start']['x']), float(scenario['start']['y']))
    goal = (float(scenario['goal']['x']), float(scenario['goal']['y']))
    vehicle = _vehicle(manifest)
    metadata = _verified_map(manifest)
    grid = metadata.grid
    key = (manifest['map_yaml_sha256'], manifest['map_image_sha256'], start, goal, tuple(vehicle.values()))
    with _cache_lock:
        cached = _cache.get(key)
        if cached is not None:
            _cache.move_to_end(key)
    if cached is None:
        cached = _compute(grid, start, goal, vehicle)
        with _cache_lock:
            _cache[key] = cached
            while len(_cache) > CACHE_SIZE:
                _cache.popitem(last=False)
    metrics, reference = cached
    map_path = Path(scenario['map_path'])
    return {'run': run_id, 'case': case_id, 'scenario': scenario.get('name', ''),
            'map': {'label': f'{map_path.parent.name}/{map_path.stem}', 'yaml_sha256': manifest['map_yaml_sha256'],
                    'image_sha256': manifest['map_image_sha256'], 'width_cells': grid.width,
                    'height_cells': grid.height, 'resolution_m': grid.resolution},
            'start': list(start), 'goal': list(goal), 'vehicle': vehicle,
            'metrics': [dict(metric) for metric in metrics],
            'reference': {**reference, 'points': [list(point) for point in reference['points']]},
            'method': METHOD}
