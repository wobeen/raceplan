"""Generate and check the fixed benchmark input set v1, then write its suite file (raceplan-benchmark).

    raceplan-benchmark --output-dir results/raw/benchmark-v1/inputs
    raceplan-benchmark --output-dir results/raw/benchmark-v1/inputs --run results/raw/benchmark-v1/run

A functional fixed input set for running planners under the same conditions; not a research held-out. The spec
(raceplan/benchmark_v1.json, shipped with the package) names the generator revision, kinds, parameters, map seeds, driving seeds
and run settings, and pins the sha256 of every generated file. Each kind is made with `raceplan-generate create` and
checked with `raceplan-generate verify`; then every file is compared with the pinned sha256 and suite.yaml is written
next to the families. Exit codes: 0 inputs match the spec (and the suite run, if asked, succeeded), 1 a mismatch or
I/O error, 2 bad arguments; with --run, a failing suite run returns its own exit code.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from raceplan import generate, seed_maps

DEFAULT_SPEC = Path(__file__).with_name('benchmark_v1.json')  # Installed with the package, so it works outside the repo.


def load_spec(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def suite_text(spec):
    """The suite file for the generated folder: cases in spec order, settings exactly as the spec gives them."""
    settings = spec['suite']
    lines = ['# RacePlan benchmark v1 (functional fixed input, not a research held-out). Written by raceplan-benchmark.',
             'version: 1', 'cases:']
    for entry in spec['kinds']:
        for member in entry['members']:
            lines += [f'  - id: {entry["kind"]}-s{member["seed"]}',
                      f'    scenario: {entry["kind"]}/members/{member["name"]}/q0.yaml']
    noise = settings['noise']
    lines += [f'planners: [{", ".join(settings["planners"])}]',
              f'simulation_seeds: [{", ".join(str(seed) for seed in settings["simulation_seeds"])}]',
              f'baseline: {settings["baseline"]}',
              f'report_seed: {settings["report_seed"]}',
              f'inflation_radius_m: {settings["inflation_radius_m"]}',
              f'spacing_m: {settings["spacing_m"]}',
              'noise:',
              f'  initial_position_std_m: {noise["initial_position_std_m"]}',
              f'  steering_std_rad: {noise["steering_std_rad"]}']
    return '\n'.join(lines) + '\n'


def check(spec, out):
    """Problems between the generated folder and the spec's pinned values (empty when everything matches)."""
    out = Path(out)
    problems = []
    if spec['generator'] != 'raceplan.seed_maps' or spec['revision'] != seed_maps.REVISION:
        problems.append(f'spec needs generator revision {spec["revision"]}; this RacePlan has {seed_maps.REVISION}')
    for entry in spec['kinds']:
        kind = entry['kind']
        folder = out / kind
        for path, expected in [(f'{kind}/family.json', entry['family_json_sha256'])] + [
                (f'{kind}/{name}', digest) for member in entry['members'] for name, digest in member['files'].items()]:
            try:
                actual = sha256((out / path).read_bytes()).hexdigest()
            except OSError as exc:
                problems.append(f'cannot read {path}: {exc}')
                continue
            if actual != expected:
                problems.append(f'sha256 differs from the spec: {path}')
        try:
            record = json.loads((folder / 'family.json').read_text(encoding='ascii'))
        except (OSError, ValueError) as exc:
            problems.append(f'cannot read {kind}/family.json: {exc}')
            continue
        rejected = [member['seed'] for member in record['members'] if member['status'] != 'ok']
        if rejected != entry['rejected_seeds']:
            problems.append(f'{kind}: rejected seeds {rejected}, spec records {entry["rejected_seeds"]}')
    return problems


def _parser():
    parser = argparse.ArgumentParser(prog='raceplan-benchmark', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument('--output-dir', type=Path, required=True, help='a new folder for the generated inputs')
    parser.add_argument('--spec', type=Path, default=DEFAULT_SPEC, help=f'benchmark spec (default {DEFAULT_SPEC})')
    parser.add_argument('--run', type=Path, metavar='RESULTS_DIR',
                        help='also run raceplan-suite on the inputs into this new folder')
    return parser


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        spec = load_spec(args.spec)
    except (OSError, ValueError) as exc:
        parser.error(f'cannot read the spec {args.spec}: {exc}')
    if args.output_dir.exists():
        parser.error(f'{args.output_dir} already exists; choose a new --output-dir')
    if args.run is not None and args.run.exists():
        parser.error(f'{args.run} already exists; choose a new --run folder')
    for entry in spec['kinds']:
        folder = args.output_dir / entry['kind']
        first, last = entry['seeds']
        code = generate.main(['create', entry['kind'], '--seeds', f'{first}:{last}', '--revision', str(spec['revision']),
                              '--output-dir', str(folder)])
        if code not in (0, 3):  # 3: written with rejected seeds; whether that matches the spec is checked below
            return 1
        if generate.main(['verify', str(folder)]) != 0:
            return 1
    problems = check(spec, args.output_dir)
    suite_path = args.output_dir / 'suite.yaml'
    text = suite_text(spec)
    if sha256(text.encode('ascii')).hexdigest() != spec['suite_yaml_sha256']:
        problems.append('suite.yaml differs from the spec')
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print(f'benchmark v1: {len(problems)} problem(s); the inputs are not the benchmark')
        return 1
    try:
        suite_path.write_bytes(text.encode('ascii'))
    except OSError as exc:
        print(f'raceplan-benchmark: {exc}', file=sys.stderr)
        return 1
    print(f'benchmark v1: inputs match the spec ({sum(len(entry["members"]) for entry in spec["kinds"])} maps)')
    print(f'suite={suite_path}')
    if args.run is None:
        print(f'run: raceplan-suite {suite_path} --output-dir <new results folder>')
        return 0
    from raceplan import suite
    return suite.main([str(suite_path), '--output-dir', str(args.run)])


if __name__ == '__main__':
    raise SystemExit(main())
