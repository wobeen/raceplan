"""One self-contained HTML file for a saved run, built in-process by raceplan-report."""
from __future__ import annotations

import base64
import json
from pathlib import Path
import re
import tempfile

from raceplan import report
from raceplan.gui.data import _state_file


class RunNotFinished(RuntimeError):
    """The run is still being written; a report now would describe a moving target."""


def report_html(folder):
    """(html bytes, download stem). The report is generated in a temporary folder, never in the saved run;
    its PNG images are inlined as data: URIs and the provenance link becomes a data: URI as well."""
    folder = Path(folder)
    state_path = _state_file(folder)
    if state_path is not None and state_path.suffix == '.json':
        state = json.loads(state_path.read_text(encoding='utf-8-sig'))
        if isinstance(state, dict) and state.get('status') == 'running':
            raise RunNotFinished('run is still running; export the report after it finishes')
    real = folder.resolve()
    for entry in ([folder / 'analysis'] + sorted((folder / 'cases').iterdir()) if (folder / 'cases').is_dir()
                  else [folder / 'analysis']):
        # The report reads the run's own cases and analysis; one redirected elsewhere would report another run's results.
        if entry.exists() and not entry.resolve().is_relative_to(real):
            raise ValueError(f'saved {entry.name} is redirected outside the run; reopen the original run')
    with tempfile.TemporaryDirectory(prefix='raceplan-export-') as temp:
        output = report.generate(folder, Path(temp) / 'report')
        page = output.read_text(encoding='utf-8')
        root = output.parent

        def image(match):
            name = match[1]
            if not re.fullmatch(r'images/representative_\d+\.png', name):
                raise ValueError(f'unexpected report asset: {name}')
            return 'src="data:image/png;base64,' + base64.b64encode((root / name).read_bytes()).decode('ascii') + '"'

        page = re.sub(r'src="([^"]+)"', image, page)
        provenance = base64.b64encode((root / 'provenance.json').read_bytes()).decode('ascii')
        page = page.replace('href="provenance.json"',
                            f'href="data:application/json;base64,{provenance}" download="provenance.json"')
    return page.encode('utf-8'), folder.name
