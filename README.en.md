<p align="center"><a href="README.md">한국어</a> | <strong>English</strong></p>

# RacePlan

[![CI](https://github.com/wobeen/raceplan/actions/workflows/ci.yml/badge.svg)](https://github.com/wobeen/raceplan/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/wobeen/raceplan)](https://github.com/wobeen/raceplan/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Compare Dijkstra, A*, Hybrid A*, and your own planner in a shared 2D vehicle
simulation. Save planned paths, driven trajectories, outcomes, and metrics, and compare them in a browser explorer.

> Licensed under [MIT](LICENSE). All referenced papers and open-source components are listed in
> [References and open-source components](#references-and-open-source-components).

## About

Planner comparisons usually differ in tracker, collision model and termination rules, so it is hard to tell whether a
difference comes from the path or from control. RacePlan **changes only the planner**: the same map, vehicle (bicycle
model, rectangular body collision), tracker (Pure Pursuit steering + PID speed) and noise seeds drive every planner in
closed loop, and the planned paths, driven trajectories and metrics (reached, collision, timeout, tracking error,
clearance, planning time) are saved.

- **Comparisons**: the three built-ins (Dijkstra, A*, Hybrid A*) and your planner (implement one `plan()`) on the same seeds
- **Saved-results explorer**: leaderboard, episode table, synchronized replay on the map, time series, paired deltas and scatter, run-to-run comparison
- **Planner development loop**: an editor in the explorer, watch that reruns on every save, jump to the failing line
- **Batches and maps**: multi-scenario suites, seeded maps, a functional benchmark set, HTML reports
- **Distribution**: Windows `RacePlan.exe` without Python, CI on Windows and Ubuntu

## How to use it (screens in order)

Real screens in order, so the workflow is clear without installing anything. The Windows `RacePlan.exe` and the
Python install's `raceplan-gui` show the same explorer (its labels are Korean).

**1. Open the explorer.** Double-click `RacePlan.exe` or run `raceplan-gui`; the explorer opens in your browser. At first
there are no saved runs. Press `+ 새 실행` (new run) at the top left.

![1. The explorer on first start](docs/images/guide/01-start.webp)

**2. Choose what to compare.** Pick scenarios (maps), built-in planners, driving seeds and noise. Enter your planner
file, press `클래스 찾기` (find classes) and tick the class. Read the notice that the planner code runs on this computer,
tick `이 파일들을 신뢰합니다` (I trust these files) and press `실행` (run).

![2. The new comparison dialog](docs/images/guide/02-new-run.webp)

**3. The run.** It runs in a separate process: plan and drive → analysis → figures, with the log; `실행 취소` cancels it.

![3. Running](docs/images/guide/03-running.webp)

**4. Results.** The new result opens by itself: leaderboard (reached, tracking error, planning time), episode table
(tracking error, completion time, smallest clearance), synchronized driving on the map and the Inspector (metrics, time
series and differences to the baseline planner for the chosen episode). Hovering a column name explains the metric.
Play or drag the timeline; pick an episode row or a planner to show it in the Inspector.

![4. Exploring results](docs/images/guide/04-results.webp)

**5. Paired comparison.** The `비교` (compare) tab's Paired Δ shows each planner's difference to the baseline (A*) on
the same seeds; a scatter view is there too.

![5. Paired deltas](docs/images/guide/05-compare.webp)

**6. Side-by-side replay.** Two planners replay side by side on the same time axis and scale.

![6. Side-by-side replay](docs/images/guide/06-side-by-side.webp)

**7. Edit and rerun with watch.** Open your planner file with `편집기` (editor), change it and save with `Ctrl+S`. With
watch turned on from `이 파일로 새 실행` (new run with this file), every save reruns the same comparison. Here the example
planner was changed to call Hybrid A*.

![7. Editor and watch](docs/images/guide/07-editor-watch.webp)

**8. Before and after.** The `실행 비교` (run comparison) tab pairs the open run (B) with the previous run under the same
conditions (A). The table is grouped into ① reach in each run, ② episodes paired by seed (both reached, only one,
neither) and ③ metric changes B − A over pairs that both reached (green = better, red = worse); hovering a column name
explains it, and clicking a planner row lists the per-seed results below. Here the changed `my_planner` drops from 3/3
reached to 0/3 (all planning errors).

![8. Run comparison](docs/images/guide/08-run-compare.webp)

**9. Error location.** When a planner raises, the Inspector shows the error type and message and the file and line in
your code. Expanding the map difficulty panel lists bottleneck width, margins and curvature (display heuristics, not
research results).

![9. Planning error and map difficulty](docs/images/guide/09-error.webp)

**10. Jump to the line.** `편집기에서 열기` (open in editor) opens the file at the failing line.

![10. Editor at the failing line](docs/images/guide/10-error-editor.webp)

**11. Several scenarios (suite).** Picking two or more scenarios runs a suite, which opens with a planner × case reach
matrix and totals; a cell opens that case.

![11. Suite overview](docs/images/guide/11-suite.webp)

**12. Seeded maps.** Switching the map to "seed로 지도 생성" (generate by seed) makes maps of a kind over a seed range and
runs them as a suite.

![12. Seeded map generation](docs/images/guide/12-seed-maps.webp)

**13. Export a report.** `리포트 ↓` next to the coverage badge downloads one HTML file with the figures; below is the
downloaded report.

![13. The downloaded HTML report](docs/images/guide/13-report.webp)

On the command line, `raceplan-workflow` also writes a summary figure (`comparison.png`).

![Command-line summary figure](docs/images/comparison.webp)

## Quick start

- **Windows without Python**: download `RacePlan-<version>-windows-x64.zip` from the
  [latest release](https://github.com/wobeen/raceplan/releases/latest), check it against the `.sha256` file, unzip it
  and double-click `RacePlan.exe`. The explorer opens in your browser; `+ 새 실행` (new run) starts a comparison
  ([install and usage guide](docs/WINDOWS_EXE.md), Korean).
- **Python 3.11 or newer**: clone, install, run the demo and open the explorer (details in "Core workflow").

```powershell
git clone https://github.com/wobeen/raceplan.git
cd raceplan
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[dev]"
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --simulation-seeds 0 1 2 --output-dir results/raw/comparison
.\.venv\Scripts\raceplan-gui.exe
```

On macOS and Linux use `.venv/bin/X` instead of `.\.venv\Scripts\X.exe`. Changes are in the [CHANGELOG](CHANGELOG.md),
contributing notes in [CONTRIBUTING](CONTRIBUTING.md), and security reports in [SECURITY](SECURITY.md).

## Core workflow

A PyPI package is prepared but not uploaded yet; once it is, `python -m pip install raceplan` installs the commands
and the GUI (the example maps and scenarios stay in the repository). Releasing is described in
[docs/RELEASING.md](docs/RELEASING.md) (Korean).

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

## References and open-source components

**Open-source components** (installed as dependencies, no code copied into the repository; only the editor bundle
is included as a build output)

| Name | Used for | License |
|---|---|---|
| [NumPy](https://numpy.org/) | grid and trajectory computation | BSD-3-Clause |
| [Pillow](https://python-pillow.org/) | reading map images, PNG figures | MIT-CMU (HPND) |
| [PyYAML](https://pyyaml.org/) | scenario and map settings | MIT |
| [CodeMirror 6](https://codemirror.net/) | the explorer's editor panel; the build bundle and per-package notices (`codemirror.LICENSES.txt`) are in `src/raceplan/gui/static/vendor/` | MIT |
| [esbuild](https://esbuild.github.io/) | building the CodeMirror bundle (development) | MIT |
| [pytest](https://pytest.org/) | tests (development) | MIT |
| [PyInstaller](https://pyinstaller.org/) | Windows exe build; notices ship in the exe's `licenses/` | GPL-2.0 with bootloader exception |
| [uv](https://github.com/astral-sh/uv) | locked installs and package builds (development) | MIT, Apache-2.0 |

**Algorithm and model references** (implemented in this repository from their descriptions)

- E. W. Dijkstra, "A note on two problems in connexion with graphs," *Numerische Mathematik* 1, 1959.
- P. E. Hart, N. J. Nilsson, B. Raphael, "A Formal Basis for the Heuristic Determination of Minimum Cost Paths,"
  *IEEE Trans. Systems Science and Cybernetics* 4(2), 1968. (A*)
- D. Dolgov, S. Thrun, M. Montemerlo, J. Diebel, "Path Planning for Autonomous Vehicles in Unknown Semi-structured
  Environments," *IJRR* 29(5), 2010. (Hybrid A*)
- R. C. Coulter, "Implementation of the Pure Pursuit Path Tracking Algorithm," CMU-RI-TR-92-01, 1992.
- R. Rajamani, *Vehicle Dynamics and Control*, Springer. (kinematic bicycle model)
- Maps are read in the ROS `map_server` format (yaml + grayscale image, occupancy thresholds).

**Papers and material consulted for the comparison design and research** (no code taken; used for comparison and
analysis methods and the prior-work review in [docs/LITERATURE_GAP.md](docs/LITERATURE_GAP.md), Korean)

- PathBench: unified benchmark for classical and learned planners, https://arxiv.org/abs/2203.03092
- Benchmarking Metric Ground Navigation (BARN): environment difficulty metrics, https://arxiv.org/abs/2008.13315
- F1TENTH survey and benchmarks, https://arxiv.org/abs/2402.18558
- Improved Analytic Expansions in Hybrid A*, https://doi.org/10.3390/app12125999
- Path-Tracking Hybrid A* (+ MPC), https://arxiv.org/abs/2411.14086
- Directional Guidance and Segment Weighting for Hybrid A*, https://doi.org/10.3390/app152212298
- Hybrid A* with Lemming Optimization, https://doi.org/10.3390/app15147734
- Integrated Planning and Tracking Evaluation, https://doi.org/10.1109/ISCAIT69154.2026.11477394
- Continuous-Curvature Planning and Control (path geometry under the same NMPC), https://arxiv.org/abs/2405.06290
- Adaptive Voronoi Corridor Hybrid A*, https://doi.org/10.1109/ISCER70245.2026.11681029
- Planner × controller comparison on an Ackermann vehicle, https://arxiv.org/abs/2611.24800
- ROSNavBench: ranking planner–controller pairs, https://www.mdpi.com/2218-6581/15/10/186
- Per-agent failure boundaries along measured axes, https://arxiv.org/abs/2611.06453
- Tracking-error-aware planning in narrow waterways, https://arxiv.org/abs/2611.37054
- Predicting path execution probability for vehicle–controller pairs, https://arxiv.org/abs/2611.09270
- Nav2 costmap resolution and navigation success, https://arxiv.org/abs/2609.12971
- Nav2 inflation layer documentation (inflation radius practice), https://docs.nav2.org/lyrical/configuration_and_development/configuration_guide/core_servers/costmap_2d/costmap_plugins/inflation ,
  navigation2 issue #4314, https://github.com/ros-navigation/navigation2/issues/4314

**Development tools**: Anthropic's AI coding assistant Claude (Claude Code) was used in development; commits written
with it carry `Co-Authored-By: Claude`.

## License

MIT. See [LICENSE](LICENSE).
