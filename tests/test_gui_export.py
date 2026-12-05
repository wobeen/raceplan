import http.client
import json
from pathlib import Path
import re
from threading import Thread

import pytest
import yaml

from raceplan import suite, workflow
from raceplan.gui.server import make_server

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = ROOT / 'scenarios/demo.yaml'


@pytest.fixture(scope='module')
def client(tmp_path_factory):
    root = tmp_path_factory.mktemp('export')
    assert workflow.main([str(SCENARIO), '--output-dir', str(root / 'nested/데모 batch'), '--planners', 'astar', 'dijkstra',
                          '--simulation-seeds', '0']) == 0
    config = {'version': 1, 'planners': ['astar'], 'simulation_seeds': [0], 'cases': [{'id': 'demo', 'scenario': str(SCENARIO)}]}
    (root / 'suite.yaml').write_text(yaml.safe_dump(config), encoding='utf-8')
    assert suite.main([str(root / 'suite.yaml'), '--output-dir', str(root / 'suite')]) == 0
    before = {path: path.stat().st_mtime_ns for path in root.rglob('*')}
    server = make_server(root)
    Thread(target=server.serve_forever, daemon=True).start()

    def get(path):
        connection = http.client.HTTPConnection('127.0.0.1', server.server_address[1], timeout=120)
        connection.request('GET', path, headers={'Host': f'127.0.0.1:{server.server_address[1]}'})
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response, body

    yield get, root
    server.shutdown()
    server.server_close()
    assert {path: path.stat().st_mtime_ns for path in root.rglob('*')} == before  # Saved results stay read-only.


def _assert_portable(page):
    assert re.search(r'<img src="data:image/png;base64,[A-Za-z0-9+/=]{100,}"', page)
    for link in re.findall(r'(?:src|href)="([^"]+)"', page):
        assert link.startswith('data:')


def test_workflow_run_exports_one_portable_html_file(client):
    get, _ = client
    response, body = get('/api/export/report.html?run=nested/%EB%8D%B0%EB%AA%A8%20batch')
    assert response.status == 200 and response.getheader('Content-Type') == 'text/html; charset=utf-8'
    disposition = response.getheader('Content-Disposition')
    assert disposition.startswith('attachment; filename="')
    assert "filename*=UTF-8''%EB%8D%B0%EB%AA%A8%20batch-report.html" in disposition
    disposition.encode('ascii')
    page = body.decode('utf-8')
    assert 'astar' in page and 'dijkstra' in page
    _assert_portable(page)


def test_suite_run_exports_and_unknown_run_is_404(client):
    get, _ = client
    response, body = get('/api/export/report.html?run=suite')
    assert response.status == 200
    assert 'filename="suite-report.html"' in response.getheader('Content-Disposition')
    page = body.decode('utf-8')
    assert 'Cases complete: 1/1' in page
    _assert_portable(page)
    response, body = get('/api/export/report.html?run=missing')
    assert response.status == 404 and 'error' in json.loads(body)
    assert get('/api/export/report.html')[0].status in (400, 404)


def test_running_run_is_409_and_damaged_run_is_422(client, tmp_path):
    import shutil
    _, root = client
    shutil.copytree(root / 'suite', tmp_path / 'running')
    shutil.copytree(root / 'suite', tmp_path / 'damaged')
    state_path = tmp_path / 'running/suite.json'
    state = json.loads(state_path.read_text(encoding='utf-8'))
    state['status'] = 'running'
    state_path.write_text(json.dumps(state), encoding='utf-8')
    (tmp_path / 'damaged/cases/demo/analysis/episodes.csv').write_text('broken\n', encoding='utf-8')
    server = make_server(tmp_path)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        def get(path):
            connection = http.client.HTTPConnection('127.0.0.1', server.server_address[1], timeout=120)
            connection.request('GET', path, headers={'Host': f'127.0.0.1:{server.server_address[1]}'})
            response = connection.getresponse()
            return response, response.read()
        response, body = get('/api/export/report.html?run=running')
        assert response.status == 409 and 'running' in json.loads(body)['error']
        response, body = get('/api/export/report.html?run=damaged')
        assert response.status == 422 and json.loads(body)['error']
    finally:
        server.shutdown()
        server.server_close()


def test_a_case_folder_redirected_outside_the_run_is_refused(tmp_path):
    from raceplan.gui.export import report_html
    run, other = tmp_path / 'run', tmp_path / 'other'
    (run / 'cases').mkdir(parents=True)
    other.mkdir()
    try:
        (run / 'cases' / 'demo').symlink_to(other, target_is_directory=True)
    except OSError:
        pytest.skip('creating symlinks needs a privilege here')
    with pytest.raises(ValueError, match='redirected outside the run'):  # Would report another run's results.
        report_html(run)
