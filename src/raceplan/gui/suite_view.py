"""All cases of a suite at once: totals per unit (planner, tracker), the unit x case reach matrix, and comparisons
pooled over cases.

Totals use the definitions raceplan.suite writes into summary.csv and case_summary.csv (that module is part of the
recorded research sources and is not imported for this): reached = failure_class 'reached', collisions = saved
collision flag, timeouts = simulation_status 'timeout', planning failures = planning_status other than 'success'
(planning errors are a part of them), success medians over the reached rows of all included cases together (never a
median of case medians). Only cases whose saved results were validated are counted; the coverage says which.
Comparisons apply the single-case rules to each case first and then pool, so seeds of different cases never pair.
Nothing here plans or simulates.
"""
from __future__ import annotations

from collections import Counter
from math import isclose, isfinite

import numpy as np

from raceplan.gui import analysis
from raceplan.trackers_meta import row_tracker

CHECKED_FIELDS = ('episodes_recorded', 'reached', 'collisions', 'timeouts', 'planning_failures', 'planning_errors',
                  'success_median_tracking_rmse_m', 'success_median_completion_time_s')
OPTIONAL_FIELDS = ('tracker_errors',)  # Checked when the saved totals have the column (suites written with trackers).
COUNTS = ('records', 'plotted', 'not_reached', 'no_value', 'log_axis')


def _median(values):
    return float(np.median(values)) if values else None


def summarize(rows):
    """Totals of one group of saved episode rows (text values as stored in episodes.csv, already checked by totals)."""
    reached = [row for row in rows if row['failure_class'] == 'reached']
    return {'episodes_recorded': len(rows), 'reached': len(reached),
            'collisions': sum(row['collision'] == 'True' for row in rows),
            'timeouts': sum(row['simulation_status'] == 'timeout' for row in rows),
            'planning_failures': sum(row['planning_status'] != 'success' for row in rows),
            'planning_errors': sum(row['planning_status'] == 'planning_error' for row in rows),
            'tracker_errors': sum(row.get('simulation_status') == 'tracker_error' for row in rows),
            'success_median_tracking_rmse_m': _median([float(row['tracking_rmse_m']) for row in reached]),
            'success_median_completion_time_s': _median([float(row['completion_time_s']) for row in reached]),
            'outcomes': dict(Counter(row['failure_class'] for row in rows))}


def _check_reached(case_id, row):
    """A reached episode must carry a finite value for each success median; a bad sample is an error, never dropped."""
    for field in ('tracking_rmse_m', 'completion_time_s'):
        text = row.get(field)
        try:
            value = float(text)
        except (TypeError, ValueError):
            value = None
        if value is None or not isfinite(value):
            raise ValueError(f'case {case_id}: {row.get("planner")} seed {row.get("simulation_seed")} reached the goal '
                             f'but {field} is {text!r}, not a finite number')


def planner_order(cases):
    order = []
    for case in cases:
        order += [name for name in case['planners'] if name not in order]
    return order


def unit_order(cases):
    """Units of all cases in first-seen order: [{'id', 'planner', 'tracker', 'label'}]."""
    order = {}
    for case in cases:
        for uid, planner, tracker in analysis.units(case):
            if uid not in order:
                label = next((unit.get('label') for unit in case.get('units', ()) if unit['id'] == uid), None)
                order[uid] = {'id': uid, 'planner': planner, 'tracker': tracker, 'label': label or uid}
    return list(order.values())


def _rows_of(rows, planner, tracker):
    return [row for row in rows if row['planner'] == planner and (tracker is None or row_tracker(row) == tracker)]


def totals(cases):
    """cases: [{'id', 'planners', 'rows'} (+ 'units')] of included cases. Returns (per-unit totals,
    matrix[case][unit id])."""
    for case in cases:
        for row in case['rows']:
            if row['failure_class'] == 'reached':
                _check_reached(case['id'], row)
    leaderboard = [{'planner': unit['planner'], 'tracker': unit['tracker'], 'unit': unit['id'], 'label': unit['label'],
                    **summarize([row for case in cases for row in _rows_of(case['rows'], unit['planner'], unit['tracker'])])}
                   for unit in unit_order(cases)]
    matrix = {case['id']: {uid: summarize(_rows_of(case['rows'], planner, tracker))
                           for uid, planner, tracker in analysis.units(case)} for case in cases}
    return leaderboard, matrix


def _saved_number(text):
    return None if text in (None, '') else float(text)


def check_saved(leaderboard, matrix, summary_rows, case_rows):
    """Compare the totals with the suite's own summary.csv (case_id ALL) and case_summary.csv; every difference is
    listed by file, row and field. Missing, extra (also for cases not included) and repeated rows and missing
    columns are differences too; an empty cell only matches a value that is absent (no reached episode). Rows are
    matched by planner and tracker (saved files without a tracker column drove pure pursuit) when the totals know
    their trackers, else by planner."""
    differences = []
    units = {entry['unit']: (entry['planner'], entry['tracker']) for entry in leaderboard}
    trackers = {tracker for _, tracker in units.values()}
    by_tracker, multi = trackers != {None}, len(trackers) > 1

    def text(planner, tracker):
        return analysis.unit_id(planner, tracker, multi) if by_tracker else planner

    def saved_key(row):
        return row.get('planner'), row_tracker(row) if by_tracker else None

    def note(source, key, field, saved, computed):
        differences.append({'file': source, 'row': key, 'field': field, 'saved': saved, 'computed': computed})

    def compare(source, key, computed, saved):
        if saved is None:
            note(source, key, None, None, 'row')
            return
        for field in CHECKED_FIELDS + tuple(field for field in OPTIONAL_FIELDS if field in saved):
            if field not in saved:
                note(source, key, field, 'no column', computed[field])
                continue
            mine = computed[field]
            try:
                theirs = _saved_number(saved[field])
            except (TypeError, ValueError):
                theirs = saved[field]
            same = (mine is None and theirs is None) or (
                mine is not None and isinstance(theirs, float) and isclose(float(mine), theirs, rel_tol=1e-12, abs_tol=1e-12))
            if not same:
                note(source, key, field, saved[field], mine)

    def index(source, rows, key, label):
        found = {}
        for row in rows:
            name = key(row)
            if name in found:
                note(source, label(name), None, 'repeated row', None)
            found[name] = row
        return found

    for row in summary_rows:
        if row.get('case_id') != 'ALL':
            note('summary.csv', text(*saved_key(row)), 'case_id', row.get('case_id'), 'ALL')
    saved_all = index('summary.csv', [row for row in summary_rows if row.get('case_id') == 'ALL'], saved_key,
                      lambda name: text(*name))
    for entry in leaderboard:
        key = (entry['planner'], entry['tracker'])
        compare('summary.csv', text(*key), entry, saved_all.pop(key, None))
    for name in saved_all:
        note('summary.csv', text(*name), None, 'row', None)
    saved_cases = index('case_summary.csv', case_rows, lambda row: (row.get('case_id'), *saved_key(row)),
                        lambda name: f'{name[0]} / {text(*name[1:])}')
    for case_id, computed_units in matrix.items():
        for uid, computed in computed_units.items():
            key = units.get(uid, (uid, None))
            compare('case_summary.csv', f'{case_id} / {text(*key)}', computed, saved_cases.pop((case_id, *key), None))
    for case_id, planner, tracker in saved_cases:
        note('case_summary.csv', f'{case_id} / {text(planner, tracker)}', None, 'row', None)
    return differences


def pooled_delta(cases, metric='rmse', planners=None, seeds=None, outcomes=None, pairing='planner'):
    """Paired delta of every case with the single-case rules, pooled into lanes per (unit, baseline unit)."""
    if metric not in analysis.DELTA_METRICS:
        raise analysis.BadQuery(f'unknown delta metric: {metric}')
    _, _, unit, better = analysis.DELTA_METRICS[metric]
    result = {'metric': metric, 'scope': 'all', 'unit': unit, 'better': better, 'pairing': pairing, 'lanes': [],
              'baselines': [], 'candidate': 0, 'plotted': 0, 'excluded': dict.fromkeys(analysis.EXCLUSION_REASONS, 0),
              'excluded_pairs': [], 'cases_without_baseline': []}
    lanes = {}
    for case in cases:
        part = analysis.paired_delta(case, metric, planners, seeds, outcomes, pairing)
        if pairing == 'planner' and part['baseline'] is None:
            result['cases_without_baseline'].append(case['id'])
            continue
        reference = part['baseline'] if pairing == 'planner' else part['baseline_tracker']
        if reference not in result['baselines']:
            result['baselines'].append(reference)
        for lane in part['lanes']:
            pooled = lanes.setdefault((lane['unit'], lane['baseline_unit']), {
                **{key: lane[key] for key in ('planner', 'tracker', 'unit', 'baseline', 'baseline_tracker', 'baseline_unit')},
                'points': [], 'candidate': 0, 'median': None, 'excluded': dict.fromkeys(analysis.EXCLUSION_REASONS, 0)})
            pooled['points'] += [{**point, 'case': case['id']} for point in lane['points']]
            pooled['candidate'] += lane['candidate']
            for reason, count in lane['excluded'].items():
                pooled['excluded'][reason] += count
        result['candidate'] += part['candidate']
        result['plotted'] += part['plotted']
        for reason, count in part['excluded'].items():
            result['excluded'][reason] += count
        result['excluded_pairs'] += [{**pair, 'case': case['id']} for pair in part['excluded_pairs']]
    for lane in lanes.values():
        if lane['points']:
            lane['median'] = float(np.median([point['delta'] for point in lane['points']]))
        result['lanes'].append(lane)
    single = result['baselines'][0] if len(result['baselines']) == 1 else None
    result['baseline'] = single if pairing == 'planner' else (cases[0]['baseline'] if cases else None)
    result['baseline_tracker'] = single if pairing == 'tracker' else None
    return result


def pooled_scatter(cases, x='reported', planners=None, seeds=None, outcomes=None):
    """Scatter of every case's reached episodes; counts are summed and every point and exclusion names its case."""
    if x not in analysis.SCATTER_X:
        raise analysis.BadQuery(f'unknown scatter x: {x}')
    result = {'x': x, 'x_field': analysis.SCATTER_X[x], 'y_field': 'tracking_rmse_m', 'scope': 'all',
              **dict.fromkeys(COUNTS, 0), 'points': [], 'excluded': []}
    for case in cases:
        part = analysis.scatter(case, x, planners, seeds, outcomes)
        for key in COUNTS:
            result[key] += part[key]
        result['points'] += [{**point, 'case': case['id']} for point in part['points']]
        result['excluded'] += [{**item, 'case': case['id']} for item in part['excluded']]
    return result


def planner_versions(provenance, manifests):
    """Did every case run the user planner files the suite recorded before it started? raceplan.suite hashes each file
    once (provenance.json input_sha256) and each case's workflow records the bytes it really loaded
    (comparison_manifest.json custom_planner_sources). A file saved in between makes them differ; the case's numbers
    then belong to another version than the suite's record. manifests: [(case_id, manifest)] of included cases."""
    recorded = provenance.get('input_sha256') if isinstance(provenance, dict) else None
    recorded = recorded if isinstance(recorded, dict) else {}  # An unusual record is checked as "nothing recorded".
    mismatches, checked = [], 0
    for case_id, manifest in manifests:
        sources = manifest.get('custom_planner_sources') if isinstance(manifest, dict) else None
        for name, source in (sources.items() if isinstance(sources, dict) else ()):
            if not isinstance(source, dict):
                continue
            expected = recorded.get(source.get('path'))
            checked += 1
            if expected is None or expected != source.get('sha256'):
                mismatches.append({'case': case_id, 'planner': name, 'path': source.get('path'),
                                   'recorded': str(expected or '')[:12], 'ran': str(source.get('sha256', ''))[:12]})
    return {'checked': checked, 'mismatches': mismatches}
