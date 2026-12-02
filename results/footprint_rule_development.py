"""Does footprint contact add reach prediction beyond the point-clearance model? (steering S3-D)

Pre-registered in docs/FOOTPRINT_RULE_DEVELOPMENT.md under research policy v2.  Nothing is
planned or driven: the inputs are the committed labelled units of three exposed held-out runs
(step 2, step 3', S2).  A unit is one planned astar_inflated path (query x planner); its label is
"reached" (at least 2 of 3 seeds).  Two L2-regularized logistic models are compared with
leave-one-cluster-out (maps sharing an identical raw A* path form one cluster): the base model
(point clearance, curvature, detour, family, resolution) and the same model plus one indicator,
footprint contact (min_clearance_w <= 0).  The score is the Brier score averaged per map with
equal map weight; ``decide`` compares the improvement with the registered gate.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
from pathlib import Path
import platform
import sys
from time import perf_counter

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


previous = _load('_leadin_dev_runner_for_footprint', 'results/leadin_rescue_development.py')

PLANNER = 'astar_inflated'
# registered: folder, grid resolution (m), family override, expected units, maps, reached and contact
# units (all published in the earlier result documents; a mismatch means a wrong unit set)
SOURCES = {
    'step2': {'folder': 'results/analysis/failure_rule_holdout_20261202', 'resolution': 0.2,
              'family': None, 'units': 47, 'maps': 24, 'reached': 46, 'contact': 7},
    'step3p': {'folder': 'results/analysis/corridor_rule_holdout_20261202', 'resolution': 0.1,
               'family': 'wall_gap', 'units': 32, 'maps': 16, 'reached': 14, 'contact': 23},
    's2': {'folder': 'results/analysis/resolution_rule_holdout_20261202', 'resolution': 0.1,
           'family': None, 'units': 48, 'maps': 24, 'reached': 26, 'contact': 20},
}
FAMILIES = ('offset_islands', 'slalom_walls', 'staggered_windows', 'wall_gap')
CONFIRMATION_SOURCE = 's2'   # the only source where the contact association was pre-registered
INPUT_FILES = ('drive/labelled.csv', 'predict/queries.csv')
NUMERIC = ('bottleneck_w', 'curvature_ratio', 'detour')
INDICATORS = ('resolution_0_1', 'family_slalom_walls', 'family_staggered_windows', 'family_wall_gap')
BASE = NUMERIC + INDICATORS
CANDIDATE = BASE + ('contact',)
L2_PENALTY = 1.0
NEWTON_TOLERANCE = 1e-10
NEWTON_ITERATIONS = 100
STEP_HALVINGS = 40
MIN_GAIN = 0.02
MIN_CLASS_UNITS = 8
MIN_GROUP_UNITS = 8
MIN_CONTACT_SOURCES = 2
MIN_CONTACT_PER_SOURCE = 4
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 0
TOLERANCE = 1e-9
DECISION_RULE = (
    f'Units: every planned {PLANNER} path in the registered sources with a reach label. Models: '
    f'L2-regularized logistic regression minimizing sum(-log-likelihood) + ({L2_PENALTY}/2)*||beta||^2 '
    'on features standardized with the training rows (population sd; zero-sd columns set to 0), '
    f'intercept unpenalized, Newton with step halving to {NEWTON_TOLERANCE}; base features '
    f'{list(BASE)}, candidate = base + contact (min_clearance_w <= 0). Predictions leave out one map '
    'cluster at a time (maps sharing an identical raw A* path are one cluster); '
    'score = mean over maps of the per-map Brier score. gain = base score - candidate score. untested '
    f'if reached or failed units < {MIN_CLASS_UNITS}, contact or non-contact units < {MIN_GROUP_UNITS}, '
    f'or fewer than {MIN_CONTACT_SOURCES} sources with >= {MIN_CONTACT_PER_SOURCE} contact units; '
    f'selected iff gain >= {MIN_GAIN} (tolerance {TOLERANCE}); otherwise not_selected. A selected '
    f'result counts as evidence for a held-out (S3-H) only if the gain over the {CONFIRMATION_SOURCE} '
    f'maps alone, from the same held-out-cluster predictions, is also >= {MIN_GAIN}.'
)
INTERPRETATION = {
    'selected': 'on the exposed units footprint contact adds at least the registered Brier gain over '
                'point clearance, curvature, detour, family and resolution; both models are frozen as '
                'candidates for a separately registered held-out (S3-H); this is not validation',
    'selected_discovery_driven': 'the pooled gain clears the gate but the gain on the S2 maps (the only '
                                 'pre-registered confirmation) does not: the pass is driven by the '
                                 "step-3' sample where the association was first seen; not evidence for S3-H",
    'not_selected': 'footprint contact does not add the registered gain beyond the base model on the '
                    'exposed units; this does not show that the base features explain the association '
                    '(low power and opposite directions across sources also give a small gain)',
    'untested': 'too few units in a class, a contact group or across sources',
}
FOLLOW_UP = {
    'selected': 'record; S3-H needs its own pre-registration, review, steering check and user approval',
    'selected_discovery_driven': "record; not evidence for S3-H (driven by the step-3' discovery sample); "
                                 'steering check, returning to features/GUI is the default',
    'not_selected': 'record negative; steering check (consecutive negative: consider returning to '
                    'features/GUI) and user decision',
    'untested': 'record; no rerun',
    'aborted': 'record only; no rerun',
}


# ---------------------------------------------------------------- inputs
def load_units(sources=SOURCES, root=ROOT):
    """(rows, input sha256) for every planned inflated A* unit; checks registered counts."""
    rows, hashes, path_files = [], {}, []
    for name, spec in sources.items():
        folder = root / spec['folder']
        for relative in INPUT_FILES:
            path = folder / relative
            hashes[(Path(spec['folder']) / relative).as_posix()] = previous.digest(path)
        families = {q['case']: q['family'] for q in previous.read_csv(folder / 'predict/queries.csv')}
        kept = [r for r in previous.read_csv(folder / 'drive/labelled.csv')
                if r['planner'] == PLANNER and r['planning_status'] == 'success']
        if any(r['reached'] not in ('True', 'False') for r in kept):
            raise ValueError(f'{name}: a planned unit has no reach label')
        maps = {r['map_id'] for r in kept}
        if len(kept) != spec['units'] or len(maps) != spec['maps']:
            raise ValueError(f'{name}: {len(kept)} units on {len(maps)} maps, registered '
                             f"{spec['units']} on {spec['maps']}")
        source_rows = []
        for r in kept:
            family = spec['family'] or families[r['case']]
            if family not in FAMILIES:
                raise ValueError(f"{name}/{r['case']}: unregistered family {family!r}")
            values = {k: float(r[k]) for k in (*NUMERIC, 'min_clearance_w')}
            if not all(np.isfinite(list(values.values()))):
                raise ValueError(f"{name}/{r['case']}: non-finite feature")
            relative = (Path(spec['folder']) / 'predict/paths' / f"{r['case']}.json").as_posix()
            record = json.loads((root / relative).read_text(encoding='utf-8'))
            hashes[relative] = previous.digest(root / relative)
            path_files.append(relative)
            astar = [[round(p[0], 9), round(p[1], 9)] for p in record['plans']['astar']['poses']]
            source_rows.append({'source': name, 'case': r['case'], 'map_id': f"{name}:{r['map_id']}",
                                'family': family, 'resolution': spec['resolution'],
                                'reached': r['reached'] == 'True', **values,
                                'resolution_0_1': float(spec['resolution'] < 0.15),
                                'family_slalom_walls': float(family == 'slalom_walls'),
                                'family_staggered_windows': float(family == 'staggered_windows'),
                                'family_wall_gap': float(family == 'wall_gap'),
                                'contact': float(values['min_clearance_w'] <= 0.0),
                                'astar_path': json.dumps(astar) if astar else None})
        reached = sum(r['reached'] for r in source_rows)
        contact = sum(r['contact'] for r in source_rows)
        if reached != spec['reached'] or contact != spec['contact']:
            raise ValueError(f"{name}: {reached} reached and {contact} contact units, registered "
                             f"{spec['reached']} and {spec['contact']}")
        rows += source_rows
    assign_clusters(rows)
    return rows, hashes, path_files


def assign_clusters(rows):
    """row['cluster']: maps merged when they share an identical raw A* path (union-find)."""
    parent = {r['map_id']: r['map_id'] for r in rows}

    def find(item):
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    first = {}
    for r in rows:
        if r['astar_path'] is not None:
            other = first.setdefault(r['astar_path'], r['map_id'])
            parent[find(r['map_id'])] = find(other)
    for r in rows:
        r['cluster'] = find(r['map_id'])


def check_tracked(paths):
    """Inputs must be committed files; repository_state already refuses a dirty tracked tree."""
    if paths:
        previous.git('ls-files', '--error-unmatch', '--', *paths)


# ---------------------------------------------------------------- model
def _sigmoid(z):
    return 0.5 * (1.0 + np.tanh(0.5 * z))


def _objective(design, y, beta, ridge):
    eta = design @ beta
    return float(np.sum(np.logaddexp(0.0, eta) - y * eta) + 0.5 * beta @ ridge @ beta)


def fit_logistic(x, y, penalty=L2_PENALTY):
    """Standardize on these rows, then damped Newton on the penalized log-likelihood (intercept free)."""
    y = np.asarray(y, float)
    if y.min() == y.max():
        raise ValueError('a training set with one class has no finite unpenalized intercept')
    mean, sd = x.mean(axis=0), x.std(axis=0)
    scale = np.where(sd > 0, sd, 1.0)
    z = np.where(sd > 0, (x - mean) / scale, 0.0)
    design = np.column_stack([np.ones(len(z)), z])
    ridge = np.diag([0.0] + [penalty] * z.shape[1])
    beta = np.zeros(design.shape[1])
    current = _objective(design, y, beta, ridge)
    for _ in range(NEWTON_ITERATIONS):
        p = _sigmoid(design @ beta)
        gradient = design.T @ (p - y) + ridge @ beta
        hessian = design.T @ (design * (p * (1 - p))[:, None]) + ridge
        step = np.linalg.lstsq(hessian, gradient, rcond=None)[0]
        size = 1.0
        for _ in range(STEP_HALVINGS):
            trial = beta - size * step
            value = _objective(design, y, trial, ridge)
            if value <= current + 1e-12 * max(1.0, abs(current)):   # rounding near the optimum
                break
            size *= 0.5
        else:
            raise ValueError('step halving found no decrease')
        beta, current = trial, value
        if np.max(np.abs(step)) < NEWTON_TOLERANCE:   # the full Newton step is negligible
            return {'mean': mean, 'scale': scale, 'used': sd > 0, 'beta': beta}
    raise ValueError('Newton did not converge')


def predict_logistic(model, x):
    z = np.where(model['used'], (x - model['mean']) / model['scale'], 0.0)
    return _sigmoid(model['beta'][0] + z @ model['beta'][1:])


def matrix(rows, names):
    return np.array([[row[n] for n in names] for row in rows], float).reshape(len(rows), len(names))


def leave_one_map_out(rows, names):
    """Predictions with each map cluster (maps sharing a raw A* path) left out in turn."""
    y = np.array([r['reached'] for r in rows], float)
    x = matrix(rows, names)
    clusters = np.array([r['cluster'] for r in rows])
    p = np.empty(len(rows))
    for c in sorted(set(clusters)):
        test = clusters == c
        p[test] = predict_logistic(fit_logistic(x[~test], y[~test]), x[test])
    return p


def leave_one_source_out(rows, names):
    y = np.array([r['reached'] for r in rows], float)
    x = matrix(rows, names)
    sources = np.array([r['source'] for r in rows])
    p = np.empty(len(rows))
    for s in sorted(set(sources)):
        test = sources == s
        p[test] = predict_logistic(fit_logistic(x[~test], y[~test]), x[test])
    return p


def per_map_brier(rows, p):
    """{map: Brier score of its units}."""
    out = {}
    for m in sorted({r['map_id'] for r in rows}):
        idx = [i for i, r in enumerate(rows) if r['map_id'] == m]
        out[m] = float(np.mean([(p[i] - rows[i]['reached']) ** 2 for i in idx]))
    return out


def map_score(rows, p):
    scores = per_map_brier(rows, p)
    return float(np.mean(list(scores.values()))) if scores else None


def bootstrap_gain(base_maps, candidate_maps, resamples=BOOTSTRAP_RESAMPLES, seed=BOOTSTRAP_SEED):
    """95% percentile interval of the mean per-map gain, maps resampled with replacement."""
    keys = sorted(base_maps)
    diff = np.array([base_maps[k] - candidate_maps[k] for k in keys])
    rng = np.random.default_rng(seed)
    means = diff[rng.integers(0, len(diff), size=(resamples, len(diff)))].mean(axis=1)
    return [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]


# ---------------------------------------------------------------- decision
def eligibility(rows):
    reached = sum(r['reached'] for r in rows)
    contact = [r for r in rows if r['contact']]
    per_source = {s: sum(r['source'] == s for r in contact) for s in sorted({r['source'] for r in rows})}
    return {'units': len(rows), 'reached': reached, 'failed': len(rows) - reached,
            'contact': len(contact), 'non_contact': len(rows) - len(contact),
            'contact_per_source': per_source,
            'sources_with_contact': sum(n >= MIN_CONTACT_PER_SOURCE for n in per_source.values())}


def decide(rows, p_base, p_candidate):
    counts = eligibility(rows)
    base_maps, candidate_maps = per_map_brier(rows, p_base), per_map_brier(rows, p_candidate)
    base_score = float(np.mean(list(base_maps.values()))) if base_maps else None
    candidate_score = float(np.mean(list(candidate_maps.values()))) if candidate_maps else None
    gain = None if base_score is None else base_score - candidate_score
    if (min(counts['reached'], counts['failed']) < MIN_CLASS_UNITS
            or min(counts['contact'], counts['non_contact']) < MIN_GROUP_UNITS
            or counts['sources_with_contact'] < MIN_CONTACT_SOURCES):
        verdict = 'untested'
    elif gain >= MIN_GAIN - TOLERANCE:
        verdict = 'selected'
    else:
        verdict = 'not_selected'
    confirmation = [r for r in rows if r['source'] == CONFIRMATION_SOURCE]
    idx = [i for i, r in enumerate(rows) if r['source'] == CONFIRMATION_SOURCE]
    confirmation_gain = (map_score(confirmation, np.asarray(p_base)[idx])
                         - map_score(confirmation, np.asarray(p_candidate)[idx])) if idx else None
    evidence = (verdict == 'selected' and confirmation_gain is not None
                and confirmation_gain >= MIN_GAIN - TOLERANCE)
    key = 'selected_discovery_driven' if verdict == 'selected' and not evidence else verdict
    return {'rule': DECISION_RULE, 'verdict': verdict, 'interpretation': INTERPRETATION[key],
            'follow_up': FOLLOW_UP[key], 'counts': counts, 'maps': len(base_maps),
            'clusters': len({r['cluster'] for r in rows}),
            'base_brier': base_score, 'candidate_brier': candidate_score, 'gain': gain,
            'confirmation_source': CONFIRMATION_SOURCE, 'confirmation_gain': confirmation_gain,
            'evidence_for_holdout': evidence,
            'base_per_map': base_maps, 'candidate_per_map': candidate_maps}


def describe(model, names):
    return {'intercept': float(model['beta'][0]),
            'standardized_coefficients': dict(zip(names, map(float, model['beta'][1:]))),
            'mean': dict(zip(names, map(float, model['mean']))),
            'scale': dict(zip(names, map(float, model['scale']))),
            'used': dict(zip(names, map(bool, model['used'])))}


def descriptive(rows, p_base, p_candidate):
    y = np.array([r['reached'] for r in rows], bool)

    def ba(p):
        predicted = np.asarray(p) >= 0.5
        if y.all() or not y.any():
            return None
        return float((np.mean(predicted[y]) + np.mean(~predicted[~y])) / 2)

    out = {'bootstrap_gain_95': bootstrap_gain(per_map_brier(rows, p_base), per_map_brier(rows, p_candidate)),
           'balanced_accuracy_at_0_5': {'base': ba(p_base), 'candidate': ba(p_candidate)},
           'per_source': {}, 'leave_one_source_out': {}}
    lo_base, lo_candidate = leave_one_source_out(rows, BASE), leave_one_source_out(rows, CANDIDATE)
    for s in sorted({r['source'] for r in rows}):
        idx = [i for i, r in enumerate(rows) if r['source'] == s]
        sub = [rows[i] for i in idx]
        out['per_source'][s] = {'base': map_score(sub, p_base[idx]), 'candidate': map_score(sub, p_candidate[idx])}
        out['leave_one_source_out'][s] = {'base': map_score(sub, lo_base[idx]),
                                          'candidate': map_score(sub, lo_candidate[idx])}
    contact_only = leave_one_map_out(rows, ('contact',))
    out['contact_only_brier'] = map_score(rows, contact_only)
    return out


# ---------------------------------------------------------------- run
UNIT_COLUMNS = ('source', 'case', 'map_id', 'cluster', 'family', 'resolution', 'reached', *NUMERIC,
                'min_clearance_w', 'contact', 'lomo_p_base', 'lomo_p_candidate')


def source_files():
    return [Path(__file__).resolve(), ROOT / 'results/leadin_rescue_development.py']


def run(output: Path, prereg_commit: str, sources=SOURCES):
    if output.exists():
        raise ValueError('output directory already exists')
    state = previous.repository_state(prereg_commit)
    if state['run_commit'] != state['prereg_commit']:
        raise ValueError('the run happens at the pre-registration commit itself')
    check_tracked([f"{spec['folder']}/{name}" for spec in sources.values() for name in INPUT_FILES])
    output.mkdir(parents=True)
    started = perf_counter()
    previous.write_json(output / 'run_start.json', {**state, 'phase': 'development'})
    stage = 'load'
    try:
        rows, inputs, path_files = load_units(sources)
        check_tracked(path_files)
        protocol = {'kind': 'development_on_exposed_labels_no_planning_no_driving',
                    'policy': 'research policy v2; steering S3-D', **state,
                    'uv_lock_sha256': previous.digest(ROOT / 'uv.lock'),
                    'python': sys.version.split()[0], 'platform': platform.platform(),
                    'numpy': np.__version__, 'sources': sources, 'base_features': list(BASE),
                    'candidate_features': list(CANDIDATE), 'decision_rule': DECISION_RULE,
                    'input_sha256': inputs,
                    'source_sha256': {previous.rel(p): previous.digest(p) for p in source_files()}}
        previous.write_json(output / 'protocol_start.json', protocol)
        stage = 'fit'
        p_base, p_candidate = leave_one_map_out(rows, BASE), leave_one_map_out(rows, CANDIDATE)
        decision = decide(rows, p_base, p_candidate)
        try:
            decision['descriptive'] = descriptive(rows, p_base, p_candidate)
        except Exception as exc:   # descriptive only: never turns a computed verdict into aborted
            decision['descriptive'] = {'error': f'{type(exc).__name__}: {exc}'}
        for row, pb, pc in zip(rows, p_base, p_candidate):
            row['lomo_p_base'], row['lomo_p_candidate'] = float(pb), float(pc)
        with (output / 'units.csv').open('x', newline='', encoding='utf-8') as stream:
            writer = csv.DictWriter(stream, fieldnames=UNIT_COLUMNS, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(rows)
        previous.write_json(output / 'decision.json', decision)   # the verdict is kept even if a later step fails
        stage = 'models'
        y = np.array([r['reached'] for r in rows], float)
        models = {'frozen': decision['evidence_for_holdout'],
                  'base': {'features': list(BASE), **describe(fit_logistic(matrix(rows, BASE), y), BASE)},
                  'candidate': {'features': list(CANDIDATE),
                                **describe(fit_logistic(matrix(rows, CANDIDATE), y), CANDIDATE)}}
        previous.write_json(output / 'models.json', models)
        previous.write_json(output / 'protocol.json', protocol | {'wall_time_s': perf_counter() - started})
    except BaseException as exc:
        previous.write_json(output / 'aborted.json', {
            **state, 'stage': stage, 'error': f'{type(exc).__name__}: {exc}',
            'follow_up': FOLLOW_UP['aborted'], 'wall_time_s': perf_counter() - started})
        raise
    return decision


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--prereg-commit', required=True)
    args = parser.parse_args(argv)
    decision = run(args.output_dir.resolve(), args.prereg_commit)
    print(json.dumps({k: v for k, v in decision.items() if not k.endswith('per_map') and k != 'rule'},
                     indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
