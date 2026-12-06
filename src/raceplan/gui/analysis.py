"""Paired delta, scatter and side-by-side replay timelines over saved episodes; never plans or simulates.

A comparison unit is one (planner, tracker) pair. Its id is the planner name when the run drove one tracker and
``planner:tracker`` otherwise (names never contain a colon); filters and replay slots take these ids, and a bare
planner name also selects all of that planner's trackers in a filter. Cases written by hand without units have one
unit per planner.
"""
from __future__ import annotations

from statistics import median

DELTA_METRICS = {
    'rmse': ('delta_tracking_rmse_m', 'both_reached', 'm', 'lower'),
    'time': ('delta_completion_time_s', 'both_reached', 's', 'lower'),
    'clearance': ('delta_driving_min_sampled_clearance_m', 'both_driven', 'm', 'higher'),
}
SCATTER_X = {'reported': 'planning_time_ms', 'runner': 'runner_planning_time_ms'}
EXCLUSION_REASONS = ('missing_pair', 'filtered_outcome', 'condition', 'no_delta')
PAIRINGS = ('planner', 'tracker')
REACHED = 'reached'


class BadQuery(ValueError):
    """The requested metric or option is not supported."""


def unit_id(planner, tracker, multi):
    return f'{planner}:{tracker}' if multi else planner


def units(case):
    """[(unit id, planner, tracker)] in display order."""
    if 'units' in case:
        return [(unit['id'], unit['planner'], unit['tracker']) for unit in case['units']]
    return [(name, name, None) for name in case['planners']]


def _uid(row):
    return row.get('unit', row['planner'])


def _selection(case, planners, seeds, outcomes):
    """Chosen unit ids (a filter entry names a unit id or a planner), seeds and outcomes."""
    listed = units(case)
    if planners is None:
        chosen = {uid for uid, _, _ in listed}
    else:
        names = set(planners)
        chosen = {uid for uid, planner, _ in listed if uid in names or planner in names}
    return (chosen, set(case['seeds']) if seeds is None else set(seeds),
            None if outcomes is None else set(outcomes))


def _excluded(planner, tracker, uid, seed, reason):
    return {'planner': planner, 'tracker': tracker, 'unit': uid, 'seed': seed, 'reason': reason}


def paired_delta(case, metric='rmse', planners=None, seeds=None, outcomes=None, pairing='planner'):
    """Plot every compared unit x seed pair once and count each excluded pair under one reason.

    pairing 'planner': each unit against the saved baseline planner under the same tracker (looked up even when it is
    not selected). pairing 'tracker' (runs with several trackers): each unit against the same planner under the saved
    baseline tracker. The outcome filter applies to the compared unit's episode. Pairs without a saved row are never
    drawn at zero. `excluded_pairs` names the reason for every compared pair that is not drawn, including pairs left
    out by the unit or seed filter, so the page can say why a selected episode has no point."""
    if metric not in DELTA_METRICS:
        raise BadQuery(f'unknown delta metric: {metric}')
    if pairing not in PAIRINGS:
        raise BadQuery(f'unknown pairing: {pairing}')
    trackers = case.get('trackers') or [None]
    if pairing == 'tracker' and len(trackers) < 2:
        raise BadQuery('tracker pairing needs a run with more than one tracker')
    field, condition, unit, better = DELTA_METRICS[metric]
    baseline, baseline_tracker = case['baseline'], case.get('baseline_tracker')
    result = {'metric': metric, 'unit': unit, 'better': better, 'baseline': baseline, 'pairing': pairing,
              'baseline_tracker': baseline_tracker, 'lanes': [], 'candidate': 0, 'plotted': 0,
              'excluded': dict.fromkeys(EXCLUSION_REASONS, 0), 'excluded_pairs': []}
    if pairing == 'planner' and baseline is None:
        return result
    chosen_units, chosen_seeds, chosen_outcomes = _selection(case, planners, seeds, outcomes)
    pairs = {(pair['planner'], pair.get('tracker'), pair['simulation_seed']): pair for pair in case['pairs']
             if pair.get('pairing', 'planner') == pairing}
    episodes = {(_uid(row), row['simulation_seed']): row for row in case['episodes']}
    multi = len(trackers) > 1
    for uid, planner, tracker in units(case):
        if (planner == baseline) if pairing == 'planner' else (tracker == baseline_tracker):
            continue
        if uid not in chosen_units:
            result['excluded_pairs'] += [_excluded(planner, tracker, uid, seed, 'filtered_planner') for seed in case['seeds']]
            continue
        reference = (unit_id(baseline, tracker, multi), baseline, tracker) if pairing == 'planner' else (
            unit_id(planner, baseline_tracker, multi), planner, baseline_tracker)
        lane = {'planner': planner, 'tracker': tracker, 'unit': uid, 'baseline_unit': reference[0],
                'baseline': reference[1], 'baseline_tracker': reference[2], 'points': [], 'candidate': 0,
                'median': None, 'excluded': dict.fromkeys(EXCLUSION_REASONS, 0)}
        for seed in case['seeds']:
            if seed not in chosen_seeds:
                result['excluded_pairs'].append(_excluded(planner, tracker, uid, seed, 'filtered_seed'))
                continue
            lane['candidate'] += 1
            pair, episode = pairs.get((planner, tracker, seed)), episodes.get((uid, seed))
            if pair is None or episode is None:
                reason = 'missing_pair'
            elif chosen_outcomes is not None and episode['failure_class'] not in chosen_outcomes:
                reason = 'filtered_outcome'
            elif not pair[condition]:
                reason = 'condition'
            elif pair[field] is None:
                reason = 'no_delta'
            else:
                reason = None
                lane['points'].append({'seed': seed, 'delta': pair[field], 'episode_id': episode['episode_id'],
                                       'outcome': episode['failure_class']})
            if reason:
                lane['excluded'][reason] += 1
                result['excluded_pairs'].append(_excluded(planner, tracker, uid, seed, reason))
        if lane['points']:
            lane['median'] = median(point['delta'] for point in lane['points'])
        result['lanes'].append(lane)
        result['candidate'] += lane['candidate']
        result['plotted'] += len(lane['points'])
        for reason, count in lane['excluded'].items():
            result['excluded'][reason] += count
    return result


def scatter(case, x='reported', planners=None, seeds=None, outcomes=None):
    """Plot reached episodes as planning time x tracking RMSE; every other filtered record is counted.
    `excluded` names the reason for every episode without a point, including ones the filters leave out."""
    if x not in SCATTER_X:
        raise BadQuery(f'unknown scatter x: {x}')
    field = SCATTER_X[x]
    chosen_units, chosen_seeds, chosen_outcomes = _selection(case, planners, seeds, outcomes)
    result = {'x': x, 'x_field': field, 'y_field': 'tracking_rmse_m', 'records': 0, 'plotted': 0,
              'not_reached': 0, 'no_value': 0, 'log_axis': 0, 'points': [], 'excluded': []}
    for row in case['episodes']:
        key = {'planner': row['planner'], 'tracker': row.get('tracker'), 'unit': _uid(row), 'seed': row['simulation_seed']}
        if key['unit'] not in chosen_units:
            result['excluded'].append({**key, 'reason': 'filtered_planner'})
            continue
        if row['simulation_seed'] not in chosen_seeds:
            result['excluded'].append({**key, 'reason': 'filtered_seed'})
            continue
        if chosen_outcomes is not None and row['failure_class'] not in chosen_outcomes:
            result['excluded'].append({**key, 'reason': 'filtered_outcome'})
            continue
        result['records'] += 1
        if row['failure_class'] != REACHED:
            reason = 'not_reached'
        elif row[field] is None or row['tracking_rmse_m'] is None:
            reason = 'no_value'
        elif row[field] <= 0:
            reason = 'log_axis'
        else:
            result['plotted'] += 1
            result['points'].append({**key, 'plan_id': row['plan_id'], 'episode_id': row['episode_id'],
                                     'x': row[field], 'y': row['tracking_rmse_m']})
            continue
        result[reason] += 1
        result['excluded'].append({**key, 'reason': reason})
    return result


def trace_valid(trace):
    """Saved samples are playable only with t/x/y of equal length, no missing value and times rising from 0 s or later."""
    times = trace['t']
    return (bool(times) and len(trace['x']) == len(trace['y']) == len(times)
            and all(value is not None for key in ('t', 'x', 'y') for value in trace[key])
            and times[0] >= 0 and all(later >= earlier for earlier, later in zip(times, times[1:])))


def _replay_side(episodes, traces, unit, seed):
    """Describe one slot's saved samples as state events; never invent motion before or after them."""
    uid, planner, tracker = unit
    row = episodes.get((uid, seed))
    side = {'planner': planner, 'tracker': tracker, 'unit': uid, 'episode_id': None, 'plan_id': None, 'outcome': None,
            'samples': 0, 'start_s': None, 'end_s': None, 'reason': None, 'events': [[0.0, 'no_record']]}
    if row is None:
        side['reason'] = 'missing_episode'
        return side
    side.update(episode_id=row['episode_id'], plan_id=row['plan_id'] or None, outcome=row['failure_class'])
    trace = traces.get(row['episode_id'])
    times = trace['t'] if trace else []
    side['samples'] = len(times)
    if not times:
        side['reason'] = 'no_samples'
        return side
    if not trace_valid(trace):
        side['reason'] = 'invalid_samples'
        return side
    start, end = times[0], times[-1]
    events = [[0.0, 'waiting']] if start > 0 else []
    if end > start:
        events.append([start, 'driving'])
    events.append([end, 'ended'])
    side.update(start_s=start, end_s=end, events=events)
    return side


def replay(case, traces, a, b, seed):
    """Put two units of one case and seed on a shared clock from 0 s to the later last saved sample."""
    listed = {unit[0]: unit for unit in units(case)}
    if a not in listed or b not in listed:
        raise BadQuery('a and b must be planners of this case' + (' (planner:tracker)' if case.get('multi_tracker') else ''))
    if a == b:
        raise BadQuery('a and b must be different planners')
    if seed not in case['seeds']:
        raise BadQuery(f'unknown seed: {seed}')
    episodes = {(_uid(row), row['simulation_seed']): row for row in case['episodes']}
    sides = [_replay_side(episodes, traces, listed[slot], seed) for slot in (a, b)]
    ends = [side['end_s'] for side in sides if side['end_s'] is not None]
    return {'seed': seed, 'duration_s': max(ends, default=0.0), 'a': sides[0], 'b': sides[1],
            'counts': {'slots': 2, 'episodes': sum(side['episode_id'] is not None for side in sides),
                       'playable': len(ends)}}
