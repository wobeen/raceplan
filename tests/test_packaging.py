"""Built distributions ship the GUI static files and keep the sdist free of result trees."""

from __future__ import annotations

import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC_FILES = (
    "raceplan/gui/static/index.html",
    "raceplan/gui/static/planner_template.txt",
    "raceplan/gui/static/vendor/codemirror.js",
    "raceplan/gui/static/vendor/codemirror.LICENSES.txt",
    "raceplan/gui/static/vendor/codemirror.manifest.json",
    "raceplan/benchmark_v1.json",
)

pytestmark = pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not on PATH")


@pytest.fixture(scope="module")
def dist_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("dist")
    subprocess.run(
        ["uv", "build", "--sdist", "--wheel", "--out-dir", str(out), str(ROOT)],
        check=True,
        capture_output=True,
        timeout=300,
    )
    return out


def test_wheel_contains_gui_static_files(dist_dir: Path) -> None:
    (wheel,) = dist_dir.glob("raceplan-*.whl")
    names = set(zipfile.ZipFile(wheel).namelist())
    assert [name for name in STATIC_FILES if name not in names] == []


def test_sdist_excludes_results_and_environments(dist_dir: Path) -> None:
    (sdist,) = dist_dir.glob("raceplan-*.tar.gz")
    with tarfile.open(sdist) as archive:
        names = archive.getnames()
    for forbidden in ("/results/", "/.venv/", "/node_modules/"):
        assert not [name for name in names if forbidden in name]
    assert any(name.endswith("/src/raceplan/gui/static/vendor/codemirror.js") for name in names)
    assert sdist.stat().st_size < 5_000_000
