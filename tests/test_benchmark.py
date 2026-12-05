from pathlib import Path
import shutil

from raceplan import benchmark, seed_maps, suite

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / 'src/raceplan/benchmark_v1.json'


def test_spec_is_the_fixed_v1_set():
    spec = benchmark.load_spec(SPEC)
    assert spec['generator'] == 'raceplan.seed_maps' and spec['revision'] == seed_maps.REVISION == 1
    assert spec['resolution_m'] == seed_maps.RESOLUTION == 0.1 and spec['reserved_map_seeds'] == [500, 515]
    assert [entry['kind'] for entry in spec['kinds']] == ['offset_islands', 'staggered_windows', 'gate']
    for entry in spec['kinds']:
        assert entry['params'] == seed_maps.normalize(entry['kind']).params  # generator defaults, no --param
        first, last = entry['seeds']
        assert first == 500 and last <= 515
        accepted = [member['seed'] for member in entry['members']]
        assert len(accepted) == 4 and sorted(accepted + entry['rejected_seeds']) == list(range(first, last + 1))
    assert spec['suite'] == {'planners': ['dijkstra', 'astar', 'hybrid_astar'], 'simulation_seeds': [0, 1, 2],
                             'baseline': 'astar', 'report_seed': 1, 'inflation_radius_m': 0.0, 'spacing_m': 0.1,
                             'noise': {'initial_position_std_m': 0.01, 'steering_std_rad': 0.01}}


def test_regeneration_matches_the_pinned_sha256_and_the_suite_loads(tmp_path, capsys):
    out = tmp_path / 'inputs'
    assert benchmark.main(['--output-dir', str(out), '--spec', str(SPEC)]) == 0
    assert 'inputs match the spec (12 maps)' in capsys.readouterr().out
    assert benchmark.check(benchmark.load_spec(SPEC), out) == []
    template = (ROOT / 'benchmarks/v1/suite.yaml').read_text(encoding='ascii')  # universal newlines: CRLF checkout too
    assert (out / 'suite.yaml').read_text(encoding='ascii') == template
    config = suite.load_config(out / 'suite.yaml')
    assert len(config['cases']) == 12 and {case['expected_episode_count'] for case in config['cases']} == {9}
    shutil.copyfile(ROOT / 'benchmarks/v1/suite.yaml', out / 'from_template.yaml')
    assert len(suite.load_config(out / 'from_template.yaml')['cases']) == 12


def test_a_changed_file_is_reported(tmp_path):
    spec = benchmark.load_spec(SPEC)
    out = tmp_path / 'inputs'
    assert benchmark.main(['--output-dir', str(out), '--spec', str(SPEC)]) == 0
    member = spec['kinds'][2]['members'][0]
    path = out / 'gate' / f'members/{member["name"]}/map.yaml'
    path.write_bytes(path.read_bytes() + b'\n')
    assert benchmark.check(spec, out) == [f'sha256 differs from the spec: gate/members/{member["name"]}/map.yaml']
