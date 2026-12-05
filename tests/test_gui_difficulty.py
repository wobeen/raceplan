import http.client
import json
import shutil
from pathlib import Path
from threading import Thread

import numpy as np
import pytest

from raceplan import workflow
from raceplan.common import OccupancyGrid
from raceplan.gui import difficulty
from raceplan.gui.data import Explorer, UnknownItem
from raceplan.gui.server import make_server

ROOT = Path(__file__).resolve().parents[1]
KEYS = {'bottleneck_width_m', 'bottleneck_vehicle_ratio', 'min_side_margin_m', 'required_curvature_per_m',
        'curvature_ratio', 'detour_ratio', 'occupancy_fraction'}


def make_run(root):
    """A saved demo batch whose map is a private copy, so a test may change its bytes."""
    (root / 'maps').mkdir(parents=True)
    for name in ('demo.yaml', 'demo.pgm'):
        shutil.copy(ROOT / 'maps' / name, root / 'maps' / name)
    (root / 'scenarios').mkdir()
    scenario = (ROOT / 'scenarios/demo.yaml').read_text(encoding='utf-8')
    (root / 'scenarios/demo.yaml').write_text(scenario, encoding='utf-8')
    assert workflow.main([str(root / 'scenarios/demo.yaml'), '--output-dir', str(root / 'runs/demo'),
                          '--planners', 'astar']) == 0
    return root / 'runs'


@pytest.fixture(scope='module')
def saved(tmp_path_factory):
    return make_run(tmp_path_factory.mktemp('difficulty'))


def serve(root):
    server = make_server(root)
    Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]

    def get(path):
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
        connection.request('GET', path, headers={'Host': f'127.0.0.1:{port}'})
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response.status, json.loads(body)
    return server, get


def test_demo_case_has_sensible_vehicle_normalized_metrics(saved):
    result = difficulty.case_difficulty(Explorer(saved), 'demo', 'batch')
    metrics = {metric['key']: metric for metric in result['metrics']}
    assert set(metrics) == KEYS
    for metric in result['metrics']:
        assert set(metric) == {'key', 'label_ko', 'value', 'unit', 'note', 'level'}
        assert metric['level'] in {'easy', 'normal', 'hard'} and metric['label_ko'] and metric['note']
    # The demo wall leaves a one-cell (1 m) gap: about three vehicle widths of 0.31 m.
    assert metrics['bottleneck_width_m']['value'] == pytest.approx(1.0)
    assert metrics['bottleneck_vehicle_ratio']['value'] == pytest.approx(1.0 / 0.31, abs=1e-3)
    assert metrics['min_side_margin_m']['value'] > 0
    assert 1.0 <= metrics['detour_ratio']['value'] < 1.2
    assert 0 <= metrics['curvature_ratio']['value'] < 1
    assert 0 < metrics['occupancy_fraction']['value'] < 1
    vehicle = result['vehicle']
    assert vehicle['width_m'] == 0.31 and vehicle['min_turning_radius_m'] == pytest.approx(0.33 / np.tan(0.45), abs=1e-4)
    assert result['reference']['kind'] == 'vehicle_width'
    assert result['reference']['points'][0] == result['start'] == [1.5, 1.5]
    assert result['reference']['points'][-1] == result['goal'] == [10.5, 6.5]
    assert result['map']['label'] == 'maps/demo' and len(result['map']['image_sha256']) == 64
    json.dumps(result, allow_nan=False)


def test_gap_narrower_than_vehicle_falls_back_and_reads_hard():
    occupied = np.zeros((20, 30), dtype=bool)
    occupied[:, 15] = True
    occupied[10, 15] = False  # One 0.1 m cell: narrower than a 0.31 m vehicle.
    grid = OccupancyGrid(occupied, 0.1)
    vehicle = {'width_m': 0.31, 'length_m': 0.58, 'wheelbase_m': 0.33, 'max_steering_angle_rad': 0.45,
               'min_turning_radius_m': 0.683, 'max_curvature_per_m': 1.464}
    metrics, reference = difficulty._compute(grid, (0.55, 0.55), (2.55, 1.85), vehicle)
    by_key = {metric['key']: metric for metric in metrics}
    assert reference['kind'] == 'free_cells'
    assert by_key['bottleneck_vehicle_ratio']['value'] < 1 and by_key['bottleneck_vehicle_ratio']['level'] == 'hard'
    assert by_key['min_side_margin_m']['value'] < 0 and by_key['detour_ratio']['value'] > 1


def test_route_answers_and_follows_error_conventions(saved):
    server, get = serve(saved)
    try:
        status, body = get('/api/difficulty?run=demo&case=batch')
        assert status == 200 and {metric['key'] for metric in body['metrics']} == KEYS
        assert get('/api/difficulty?run=missing&case=batch')[0] == 404
        assert get('/api/difficulty?run=demo&case=missing')[0] == 404
        assert get('/api/difficulty?run=demo')[0] == 400
        assert get('/api/difficulty?run=demo&run=demo&case=batch')[0] == 400
    finally:
        server.shutdown()
        server.server_close()
    with pytest.raises(UnknownItem):
        difficulty.case_difficulty(Explorer(saved), 'missing', 'batch')


def test_map_with_changed_bytes_is_refused(tmp_path):
    runs = make_run(tmp_path)
    explorer = Explorer(runs)
    assert difficulty.case_difficulty(explorer, 'demo', 'batch')['metrics']  # Loaded and cached while still intact.
    image = tmp_path / 'maps/demo.pgm'
    data = bytearray(image.read_bytes())
    data[-1] ^= 0xFF
    image.write_bytes(bytes(data))
    with pytest.raises(ValueError, match='map input hash changed'):
        difficulty.case_difficulty(explorer, 'demo', 'batch')  # The explorer's cached load does not hide the change.
    server, get = serve(runs)
    try:
        status, body = get('/api/difficulty?run=demo&case=batch')
        # A fresh explorer may already refuse the run while loading it (its own map check), with its own message.
        assert status == 422 and body['error']
    finally:
        server.shutdown()
        server.server_close()
