<p align="center"><a href="README.md">한국어</a> | <strong>English</strong></p>

# RacePlan

[![CI](https://github.com/wobeen/raceplan/actions/workflows/ci.yml/badge.svg)](https://github.com/wobeen/raceplan/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/wobeen/raceplan)](https://github.com/wobeen/raceplan/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Compare Dijkstra, A*, Hybrid A*, and your own planner in a shared 2D vehicle
simulation. Save planned paths, driven trajectories, outcomes, and metrics.

- **Use it on Windows right away**: download `RacePlan-<version>-windows-x64.zip` from the
  [latest release](https://github.com/wobeen/raceplan/releases/latest), check its hash, unzip it, and run
  `RacePlan.exe` (no Python needed; [install and usage guide](docs/WINDOWS_EXE.md), Korean).
- **Install with Python**: see "Core workflow" below. Changes are in the [CHANGELOG](CHANGELOG.md),
  contributing notes in [CONTRIBUTING](CONTRIBUTING.md), and security reports in [SECURITY](SECURITY.md).

## Core workflow

From PyPI (available once the first PyPI upload is done; until then install from the repository as below):

```powershell
python -m pip install raceplan
raceplan-gui --help
```

The PyPI package contains the commands and the GUI only. The example maps, scenarios and suites live in the
repository, so clone it to follow the examples below. Releasing is described in
[docs/RELEASING.md](https://github.com/wobeen/raceplan/blob/main/docs/RELEASING.md) (Korean).

Use Python 3.11 or newer in Windows PowerShell. From the repository root, create a fresh
virtual environment, run the demo and example suite, then generate HTML from the saved suite.

```powershell
git clone https://github.com/wobeen/raceplan.git
cd raceplan
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[dev]"
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --simulation-seeds 0 1 2 --output-dir results/raw/comparison
.\.venv\Scripts\raceplan-suite.exe examples/suite.yaml --output-dir results/raw/my_suite
.\.venv\Scripts\raceplan-report.exe results/raw/my_suite --output-dir results/reports/my_suite
```

To install locked dependencies with `uv`, replace the first two commands with
`uv sync --locked --python 3.13 --extra dev --no-editable`. The examples read their maps,
scenarios, configuration, and custom planner from the repository.

`raceplan-workflow` runs the comparison, analyzes saved results, and renders a PNG.
Choose a new `--output-dir` for each run. Outputs are `comparison.csv`, path and trajectory
CSVs, a manifest, `analysis/`, `comparison.png`, and per-phase status in `workflow.json`.

PNG counts cover every seed; `--report-seed N` selects the displayed trajectory.
`--baseline astar` selects the analysis reference. The default is A* when selected,
otherwise the first selected baseline. `--spacing 0.1` controls analysis path sampling
in metres. The runner's noise and `--inflation-radius` options are supported.

Input and seed errors are rejected before execution where possible. Custom baseline
names are checked against the completed manifest so custom code is imported only once.
On failure, later phases stop; `workflow.json` records `failed_phase` and partial outputs
remain available. There is no automatic retry in the same folder. Lower-level output
arguments such as `--output` are not accepted by the workflow command.

To analyze or render existing results independently:

```powershell
.\.venv\Scripts\raceplan-analyze.exe results/raw/comparison/comparison.csv --baseline astar --output-dir results/analysis/reanalysis
.\.venv\Scripts\python.exe -m raceplan.custom_report results/raw/comparison/comparison.csv --seed 1 --output results/figures/selected_seed.png
```

The shared simulator uses Pure Pursuit, speed PID, a bicycle model, and rectangular
vehicle collision checks. Success means reaching within 0.5 m of the goal with no
collision; final heading is descriptive. Obstacle guard and recovery are disabled
in the default runner.

`raceplan-report` also accepts a saved single-workflow folder. Open the generated
`index.html` and copy the whole report folder to share the HTML and its local PNGs.
Coverage, denominators, and deterministic selection are documented in the
[saved report guide](docs/SAVED_REPORT.md) (Korean).

## Saved results explorer

Browse saved results in your browser. With no argument it finds runs under
`results/raw` (creating it, empty, if missing); you can also open one folder directly. Viewing saved results never re-runs
planning or driving, and it only accepts connections from this computer (127.0.0.1).
Stop it with `Ctrl+C`.

```powershell
.\.venv\Scripts\raceplan-gui.exe results/raw/my_suite
```

Opened from the address the command opens or prints (it carries `#token=…`), the
`+ 새 실행` button runs a new comparison in a separate process (time limit, cancel; results go
to a new folder under `gui-runs/`). Choosing several scenarios or any noise runs it as a suite (the same
format as `raceplan-suite`, opened on all of its cases together); "클래스 찾기" lists the Planner classes of a
planner file (it is parsed, not run) as checkboxes. With a planner file selected, watch re-runs it with the same
conditions on every save. Switching the map choice to "seed로 지도 생성" generates maps from a seed range and runs them
as a suite right away (see "Seeded maps" below). `--no-run` turns running off. The same from a terminal:

```powershell
.\.venv\Scripts\raceplan-watch.exe examples/my_planner.py:MyPlanner --scenario scenarios/demo.yaml
.\.venv\Scripts\raceplan-watch.exe examples/my_planner.py:MyPlanner --scenario a.yaml --scenario b.yaml --seeds 11 12 13 --steering-std-rad 0.01
```

Every save writes a new result under `results/raw/gui-runs/` and prints reached counts per
planner (for a suite: totals of its completed cases and the failed cases); an open explorer lists it within 3 s.
`--once` runs once and reports completion in the exit code. Planner files run as code on this computer: only use
files you trust.

An opened run (single run or suite) can be downloaded with `리포트 ↓` next to the coverage badge as one self-contained
HTML file with the `raceplan-report` content and embedded images, for sharing (nothing is written to the saved results).

A suite opens on all of its cases together: totals per planner (checked against the suite's own saved totals), a
planner × case reach matrix and comparisons pooled over cases; a cell, row or point opens that case. Each run in
the list shows its planner file version (first 8 characters of the sha256) and its watch run number. The
"실행 비교" tab compares the open run with another one (by default the previous run with the same conditions)
from saved results only: cases are paired by their saved scenario and map file hashes and identical conditions,
episodes by planner and common seed, with whole-run totals, paired changes and B − A deltas kept apart.

The `편집기` (editor) button opens a planner file inside the explorer to edit and save it (CodeMirror 6, Python
highlighting). Type the full path and open it, or create a new file there from the example (an existing file is
never replaced). `Ctrl+S` saves and keeps the file's own line endings and BOM. If another editor changed the file
after it was opened, saving reports a conflict instead of overwriting it. Saving does not run anything; an active
watch on that file reruns it. A failed run (a syntax error, say) offers a jump to the error line. The editor needs
the token address (it is off with `--no-run`) and opens only local UTF-8 `.py` files up to 1 MiB, not UNC network
paths, files that are themselves links, or RacePlan's own files.

When a planner's `plan()` raises, the Inspector shows the type, the message and where in your code it happened (file
and line), with a button that opens the editor at that line (the result CSV's `planning_error_location` column).
Expanding "지도 난이도" in an opened case's Inspector shows vehicle-based map difficulty: bottleneck width and its ratio to the vehicle width, the smallest
side margin, required vs. maximum curvature, detour ratio and occupancy (computed from the saved map and vehicle; the
easy/normal/hard levels are heuristic display thresholds, not research results). Suite matrices with more than 12
cases are paged. `--window` opens the explorer in an Edge or Chrome app window (no tabs or address bar), else the
default browser.

Without Python, use the Windows `RacePlan.exe` package (zip); installing, running and building are in the
[Windows exe guide](docs/WINDOWS_EXE.md) (Korean).

## Multiple scenarios

The YAML applies common settings to sequential case workflows and writes combined
episodes, deduplicated planning, paired data, and case/overall summaries. Relative paths
are resolved from the config file. Failed cases preserve partial outputs and explicit
missing coverage; ordinary case errors allow later cases to run and produce a nonzero
final exit. See the [schema and interruption policy](docs/SUITE.md) (Korean).

## Seeded maps

`raceplan-generate` makes scattered-island, staggered-window and gate maps with their scenarios from a seed range.
The same kind, values and seed always give byte-identical files; a seed whose map has no drivable path for the default
vehicle is recorded as rejected, never redrawn. When every seed passes it also writes a `suite.yaml` to run them all.
Rules, values and exit codes are in [seeded maps](docs/SEED_MAPS.md) (Korean).

```powershell
.\.venv\Scripts\raceplan-generate.exe create staggered_windows --seeds 0:7 --output-dir generated/windows
.\.venv\Scripts\raceplan-generate.exe verify generated/windows
.\.venv\Scripts\raceplan-suite.exe generated/windows/suite.yaml --output-dir results/raw/windows
```

**Standard benchmark set v1**: `raceplan-benchmark` generates the three kinds with default values, map seeds 500–503
(12 maps) and driving seeds 0–2, and checks them against pinned sha256 values. It is a functional fixed input for running
planners under the same conditions; it is not a research held-out, was not pre-registered or independently reviewed,
and its numbers are not evidence for research claims. Commands and limits: [benchmark set](docs/BENCHMARK.md) (Korean).

## Your planner

Copy [examples/my_planner.py](examples/my_planner.py), implement `Planner.name`
and `plan(grid, start, goal, *, timeout_s=None)`, and return a `PlannerResult`.
Successful paths contain world-coordinate poses in metres and radians.
The template delegates to A* to demonstrate integration.

```powershell
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --custom-planner examples/my_planner.py:MyPlanner --simulation-seeds 0 1 2 --output-dir results/raw/custom
```

Select baselines using `--planners astar hybrid_astar`; repeat `--custom-planner`
for multiple implementations with distinct names. Loading a Python file executes
it, so use trusted code. See the [interface guide](docs/CUSTOM_PLANNER_COMPARISON.md)
(in Korean) for configuration and failure handling.
Ordinary custom `plan` exceptions and invalid results are recorded as `planning_error`
with an error type/message for every seed; the remaining comparison continues. Long diagnostics
are bounded and marked as truncated. Import/config
errors and builtin bugs still stop execution. `KeyboardInterrupt` and `SystemExit` are not
converted into planning failures. Workflow `complete` means processing finished, not that
every planner reached the goal.

## Interpretation

Every planner and simulation uses the same inflated grid; inflation defaults to
zero. Grid planners check point connectivity, while Hybrid A* checks an oriented
vehicle footprint. Planning representations therefore differ.

Each planner plans once and reuses its path across seeds. `planning_time_ms` remains
planner-reported. `runner_planning_time_ms` measures wall time around the plan call only,
excluding loading, grid copies, result validation, and driving. Both values are reused
across seeds, not independent timing samples. Legacy batches show runner timing as n/a.
The legacy `path_cost_m` column
contains planner-defined cost; analysis computes geometric length separately.
Custom planner timeouts require cooperation from the implementation.

The manifest records settings, source hashes, map provenance, and environment.
Summary, path, and trajectory CSVs preserve planning failures and driving outcomes.
See [map conventions](maps/README.md) for map inputs.

Run `.\.venv\Scripts\python.exe -m pytest -q` after installation. GitHub Actions (`.github/workflows/ci.yml`) runs the
full suite on every push and pull request on Windows (Python 3.13) and Ubuntu (3.11, 3.13), then builds the Windows
`RacePlan.exe` zip as an artifact (the build checks that the bundled RacePlan sources match the checkout byte for byte).

Research candidates such as A* path post-processing and start lead-in rescue live in `examples/`
as user planners. They did not meet the promotion criteria in held-out evaluation and are not
default planners. Candidate development and evaluation follow pre-registration, independent
review, a single run, then a separate results commit ([research procedure](docs/COMMIT_PLAN.md),
[promotion criteria](docs/FEATURE_SCOPE.md), both Korean).
Experimental candidates and historical runners are indexed separately in
[feature scope](docs/FEATURE_SCOPE.md) (Korean), [results](results/README.md), and
[handoff](docs/dev/HANDOFF.md) (internal work log, Korean), which also lists the current state and next steps. Earlier README
content is retained under [docs/archive](docs/archive/README.en.before_cleanup_20261104.md).

## License

MIT. See [LICENSE](LICENSE).
