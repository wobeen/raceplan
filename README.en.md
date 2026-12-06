<p align="center"><a href="README.md">한국어</a> | <strong>English</strong></p>

# RacePlan

[![CI](https://github.com/wobeen/raceplan/actions/workflows/ci.yml/badge.svg)](https://github.com/wobeen/raceplan/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/wobeen/raceplan)](https://github.com/wobeen/raceplan/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**A 2D driving simulator that changes only the path planner — same vehicle, same tracker, same noise — and compares
how each one actually drives.** Run Dijkstra, A*, Hybrid A* and your own planner together, save planned paths and
driven trajectories, and compare them in a browser explorer.

![The RacePlan explorer: leaderboard, synchronized driving, Inspector](docs/images/guide/04-results.webp)

> Licensed under [MIT](LICENSE). All referenced papers and open-source components are listed in
> [11. References and open-source components](#11-references-and-open-source-components).
> Lines marked ▶ expand to show details.

## Contents

- [1. About](#1-about)
- [2. Quick start](#2-quick-start)
- [3. How to use it (screens in order)](#3-how-to-use-it-screens-in-order)
- [4. Concepts and terms](#4-concepts-and-terms)
- [5. Your planner and tracker](#5-your-planner-and-tracker)
- [6. Command line](#6-command-line)
- [7. Reading results carefully](#7-reading-results-carefully)
- [8. Project structure](#8-project-structure)
- [9. Development and contributing](#9-development-and-contributing)
- [10. Research material](#10-research-material)
- [11. References and open-source components](#11-references-and-open-source-components)
- [12. License](#12-license)

## 1. About

Planner comparisons usually differ in tracker, collision model and termination rules, so it is hard to tell whether a
difference comes from **the path or the control**. RacePlan **changes only the planner** and keeps everything else fixed:
the same map, vehicle (kinematic bicycle model, rectangular body collision), tracker (Pure Pursuit steering + PID speed
by default) and noise seeds drive every planner in closed loop, and every result is saved to files. The reverse works
too: drive the same path with different trackers ([5.2](#52-choosing-a-tracker-and-your-own-steering-law)).

```mermaid
flowchart LR
    S["① Scenario<br/>map, start, goal"] --> P["② Plan<br/>planner.plan()"]
    P --> D["③ Drive<br/>tracker (Pure Pursuit by default), PID<br/>bicycle model, noise"]
    D --> R["④ Judge and save<br/>reached, collision, timeout<br/>CSV, manifest"]
    R --> E["⑤ Compare<br/>explorer, analysis, reports"]
```

- **Same-condition comparisons**: three built-in planners and yours, six trackers and your steering law, on the same map
  and seeds, recording reach, collisions, tracking error, clearance and planning time.
- **Saved-results explorer**: leaderboard, synchronized replay, paired deltas, run-to-run comparison, HTML reports; an
  editor and watch to change code and compare again.
- **Wider experiments and reproducibility**: multi-scenario suites, seeded maps, manifests with settings and source
  hashes, CI on Windows and Ubuntu.

**Usefulness and limits**: RacePlan does not replace ROS or Gazebo; it screens algorithms quickly and fairly before them.
It shows differences that planning metrics hide by actually driving ([research results](docs/LITERATURE_GAP.md), Korean),
gives the same trajectory and outcome for the same seed, and runs faster than real time. It has a kinematic model only,
with no sensors or dynamics, so there is no evidence that results carry over to a real vehicle, and default tracker gains
were chosen once on development maps ([tracker guide](docs/TRACKERS.md), Korean).

## 2. Quick start

### A. With Python (recommended; Windows, macOS, Linux; Python 3.11 or newer)

Get the sources (`git clone https://github.com/wobeen/raceplan.git`, or without Git download **Source code (zip)** from
the [latest release](https://github.com/wobeen/raceplan/releases/latest) and unzip it). In that folder:

```powershell
cd raceplan
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[mpc]"
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --simulation-seeds 0 1 2 --output-dir results/raw/comparison
.\.venv\Scripts\raceplan-gui.exe
```

The last command opens the explorer in your browser (stop it with `Ctrl+C`). It uses the example scenarios, so run it
inside the downloaded folder; on macOS and Linux use `.venv/bin/X` instead of `.\.venv\Scripts\X.exe`.

<details>
<summary>See what it looks like (terminal output and the opened explorer)</summary>

Real output of these commands in a fresh folder (download progress and a few path lines are shortened, and each cut is
marked):

![PowerShell output from pip install to opening the explorer](docs/images/guide/pip-1-terminal.webp)

The first comparison you just ran (`comparison`) shows up right away in the leaderboard, episode table and on the map;
`+ 새 실행` (new run) at the top left starts the next one. The screens that follow are in
[3. How to use it](#3-how-to-use-it-screens-in-order).

![The explorer opened after installing with pip](docs/images/guide/pip-2-explorer.webp)

</details>

<details>
<summary>Install options (without MPC, for development, commands only, PyPI)</summary>

- `[mpc]` is the optional dependency (OSQP, SciPy) of the MPC tracker. Installing just `"."` shows MPC alone as
  unavailable with the reason.
- For development and tests use `".[dev,mpc]"`, or with locked dependencies
  `uv sync --locked --python 3.13 --extra dev --extra mpc --no-editable`.
- To install only the commands without the sources: `pip install "raceplan[mpc] @ git+https://github.com/wobeen/raceplan@v0.4.0"`
  (needs Git). The example scenarios are then missing; use your own scenario files or make maps and scenarios with `raceplan-generate` (6.2).
- The package is not on PyPI (`pip install raceplan`) yet; see [docs/RELEASING.md](docs/RELEASING.md) (Korean).

</details>

### B. Try it without Python (Windows exe)

Download `RacePlan-<version>-windows-x64.zip` and its `.sha256` from the
[latest release](https://github.com/wobeen/raceplan/releases/latest), check the hash, unzip it and double-click
`RacePlan.exe`. It is not code-signed; if SmartScreen blocks it, choose "More info → Run anyway". Details are in the
[Windows exe guide](docs/WINDOWS_EXE.md) (Korean).

> The exe has been checked on the development PC and in CI (every push runs a real comparison with the built exe), not
> yet on a PC without Python. **If it does not start or shows an error, use A (Python install).** Please report the
> symptom as an [issue](https://github.com/wobeen/raceplan/issues) so it can be fixed.

## 3. How to use it (screens in order)

Thirteen real screens in four groups. The Windows `RacePlan.exe` and `raceplan-gui` show the same explorer (its labels
are Korean).

### 3.1 A first comparison

Open the explorer → pick scenarios, planners and seeds in `+ 새 실행` (new run) → run → read the results (leaderboard,
episode table, map, Inspector).

<details>
<summary>Screens 1–4</summary>

**1. Open the explorer.** Double-click `RacePlan.exe` or run `raceplan-gui`; the explorer opens in your browser. At first
there are no saved runs. Press `+ 새 실행` (new run) at the top left.

![1. The explorer on first start](docs/images/guide/01-start.webp)

**2. Choose what to compare.** Pick scenarios (maps), built-in planners, trackers, driving seeds and noise. Enter your
planner file, press `클래스 찾기` (find classes) and tick the class. Read the notice that the planner code runs on this
computer, tick `이 파일들을 신뢰합니다` (I trust these files) and press `실행` (run).

![2. The new comparison dialog](docs/images/guide/02-new-run.webp)

**3. The run.** It runs in a separate process: plan and drive → analysis → figures, with the log; `실행 취소` cancels it.

![3. Running](docs/images/guide/03-running.webp)

**4. Results.** The new result opens by itself: leaderboard (reached, tracking error, planning time), episode table
(tracking error, completion time, smallest clearance), synchronized driving on the map and the Inspector (metrics, time
series and differences to the baseline planner for the chosen episode). Hovering a column name explains the metric.
Play or drag the timeline; pick an episode row or a planner to show it in the Inspector.

![4. Exploring results](docs/images/guide/04-results.webp)

</details>

### 3.2 Comparing planners within a run

The `비교` (compare) tab shows per-seed differences to the baseline (A*) as paired deltas and a scatter, and replays two
planners side by side.

<details>
<summary>Screens 5–6</summary>

**5. Paired comparison.** The `비교` (compare) tab's Paired Δ shows each planner's difference to the baseline (A*) on
the same seeds; a scatter view is there too.

![5. Paired deltas](docs/images/guide/05-compare.webp)

**6. Side-by-side replay.** Two planners replay side by side on the same time axis and scale.

![6. Side-by-side replay](docs/images/guide/06-side-by-side.webp)

</details>

### 3.3 Editing your planner and comparing again

Edit in the explorer's editor and let watch rerun on every save → compare before and after in `실행 비교` (run
comparison) → jump to the failing line when your code raises.

<details>
<summary>Screens 7–10</summary>

**7. Edit and rerun with watch.** Open your planner file with `편집기` (editor), change it and save with `Ctrl+S`. With
watch turned on from `이 파일로 새 실행` (new run with this file), every save reruns the same comparison. Here the example
planner was changed to call Hybrid A*.

![7. Editor and watch](docs/images/guide/07-editor-watch.webp)

**8. Before and after.** The `실행 비교` (run comparison) tab pairs the open run (B) with the previous run under the same
conditions (A). The table is grouped into ① reach in each run, ② episodes paired by seed (both reached, only one,
neither) and ③ metric changes B − A over pairs that both reached (green = better, red = worse); hovering a column name
explains it, and clicking a planner row lists the per-seed results below. Here the changed `my_planner` drops from 3/3
reached to 0/3 (all planning errors). Two runs that differ only in the tracker are compared as "tracker A → B".

![8. Run comparison](docs/images/guide/08-run-compare.webp)

**9. Error location.** When a planner raises, the Inspector shows the error type and message and the file and line in
your code. Expanding the map difficulty panel lists bottleneck width, margins and curvature (display heuristics, not
research results).

![9. Planning error and map difficulty](docs/images/guide/09-error.webp)

**10. Jump to the line.** `편집기에서 열기` (open in editor) opens the file at the failing line.

![10. Editor at the failing line](docs/images/guide/10-error-editor.webp)

</details>

### 3.4 Wider experiments and sharing

Run several scenarios (a suite) or seeded maps at once, and share one HTML file from `리포트 ↓` (report).

<details>
<summary>Screens 11–13 and the command-line summary figure</summary>

**11. Several scenarios (suite).** Picking two or more scenarios runs a suite, which opens with a planner × case reach
matrix and totals; a cell opens that case. Matrices with more than 12 cases are paged.

![11. Suite overview](docs/images/guide/11-suite.webp)

**12. Seeded maps.** Switching the map to "seed로 지도 생성" (generate by seed) makes maps of a kind over a seed range and
runs them as a suite.

![12. Seeded map generation](docs/images/guide/12-seed-maps.webp)

**13. Export a report.** `리포트 ↓` next to the coverage badge downloads one HTML file with the figures (nothing is written
to the saved results); below is the downloaded report.

![13. The downloaded HTML report](docs/images/guide/13-report.webp)

On the command line, `raceplan-workflow` also writes a summary figure (`comparison.png`).

![Command-line summary figure](docs/images/comparison.webp)

</details>

## 4. Concepts and terms

A **planner** returns a path and a **tracker** drives along it. One drive of one planner × one tracker × one driving seed
is an **episode**, and episodes with the same seed are paired for comparison (**Paired Δ**).

<details>
<summary>All 15 terms</summary>

| Term | Meaning |
|---|---|
| planner | An algorithm that takes a map, start and goal and returns a path: built-in `dijkstra`, `astar`, `hybrid_astar`, or yours |
| tracker | The controller that chooses steering and acceleration to follow the planned path: `pure_pursuit` by default, five more built-ins, or your steering law |
| scenario | A YAML with the map file, start and goal poses, seeds and the planning time limit (`scenarios/`); trackers are chosen with run options (`--trackers`) |
| driving seed | The random seed of driving noise (initial pose, steering, speed measurement); every planner gets the same noise for the same seed |
| episode | One drive: one planner × one tracker × one seed |
| outcome | reached (rear-axle centre within 0.5 m of the goal without collision), collision, timeout, planning failure (no path, …), planning error (your planner raised), tracker error (your steering law raised) |
| tracking error (RMSE) | RMSE of how far the driven trajectory strays from the planned path (m); lower is better |
| completion time | Time to reach the goal (s) |
| smallest clearance | Closest distance between the vehicle body and obstacles while driving (m); higher is safer |
| planning time | Reported (by the planner) and measured (the runner timing only `plan()`), ms |
| baseline | The reference planner for paired comparisons; `astar` by default |
| Paired Δ | Metric difference between two episodes with the same seed: planner − baseline planner (same tracker), or tracker − baseline tracker (same planner) |
| suite / case | A run over several scenarios / one scenario in it |
| watch | A mode that reruns the same comparison every time you save your planner file |
| run comparison A / B | Two different runs (e.g. before and after an edit) paired by case and seed; B − A |

</details>

## 5. Your planner and tracker

### 5.1 Your planner

Copy [examples/my_planner.py](examples/my_planner.py) and implement `name` and `plan()`, then enter the file in the
explorer's `+ 새 실행` (new run) or pass `--custom-planner examples/my_planner.py:MyPlanner` on the command line.

```python
from raceplan.planners import AStarPlanner
from raceplan.planners.base import Planner


class MyPlanner(Planner):
    @property
    def name(self):
        return 'my_planner'          # the name used in results (must not clash with other planners)

    def plan(self, grid, start, goal, *, timeout_s=None):
        # grid: occupancy grid; start, goal: Pose2D(x, y, yaw) in m and rad
        # returns PlannerResult(status, path=Path(poses, cost), expanded_nodes, planning_time_s)
        return AStarPlanner().plan(grid, start, goal, timeout_s=timeout_s)
```

<details>
<summary>Command example and rules (errors, time limits)</summary>

```powershell
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --custom-planner examples/my_planner.py:MyPlanner --simulation-seeds 0 1 2 --output-dir results/raw/custom
```

- Choose built-ins with `--planners astar hybrid_astar`; repeat `--custom-planner` to add several planners.
- Planner files run as Python code on this computer: only use files you trust.
- An exception or invalid result from `plan()` is recorded as `planning_error` for that planner on every seed, with the
  cause (type, message and the location in your code, `planning_error_location`), and the comparison continues. Import or
  configuration errors and bugs in built-in planners stop the run.
- A planner's time limit (`timeout_s`) only applies if your implementation honours it.
- Interface, settings and failure handling are detailed in the [custom planner guide](docs/CUSTOM_PLANNER_COMPARISON.md) (Korean).

</details>

### 5.2 Choosing a tracker and your own steering law

Every planner's path can be driven by several trackers with the same seeds. Each planner plans once and all trackers
share that path, so differences between trackers come from driving only.

| Name (`--trackers`) | Method |
|---|---|
| `pure_pursuit` | Fixed-lookahead (0.8 m) geometric tracking. Default |
| `stanley` | Front-axle heading error + cross-track correction, with a low-speed softening term so a standstill start stays finite |
| `adaptive_pure_pursuit` | Lookahead proportional to speed |
| `rear_wheel_feedback` | Rear-axle curvature feedback |
| `lqr` | Discrete LQR on the cross-track/heading error model + path-curvature feed-forward |
| `mpc` | Constrained MPC choosing steering and acceleration together (OSQP). Python installs need `[mpc]`; the Windows exe includes it |

```powershell
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --planners astar hybrid_astar --trackers pure_pursuit stanley lqr --simulation-seeds 0 1 2 --output-dir results/raw/trackers
```

<details>
<summary>Fairness rules, changing gains, your own steering law</summary>

- Apart from MPC, trackers differ only in steering; speed control (PID, target speed, approach slow-down) is one shared
  implementation. MPC follows the same target speed but chooses acceleration itself.
- With two or more trackers, paired comparisons are either "planners (same tracker)" or "trackers (same planner; baseline is
  the first tracker or `--baseline-tracker`)".
- Change gains with `--tracker-config trackers.yaml` (e.g. `stanley: {gain: 2.0}`). Default gains and how they were chosen
  are in the [tracker guide](docs/TRACKERS.md) (Korean).
- For your own steering law, copy [examples/my_steering.py](examples/my_steering.py), implement `name` and `steer()`, and
  pass `--custom-tracker examples/my_steering.py:MySteering`. An exception or non-finite value from `steer()` ends that
  episode as `tracker_error` (type, message, code location); the rest of the comparison continues.
- The explorer's `+ 새 실행` (new run) dialog selects trackers and takes steering law files too. Suite YAML uses the
  `trackers`, `custom_trackers`, `tracker_config` and `baseline_tracker` keys.

</details>

## 6. Command line

| Command | What it does | Guide |
|---|---|---|
| `raceplan-workflow` | Run a comparison → analyze the saved results → draw a PNG | 6.1 below |
| `raceplan-suite` | Run several scenarios from a YAML in turn and total them | [docs/SUITE.md](docs/SUITE.md) |
| `raceplan-report` | Build an HTML report from a saved run or suite | [docs/SAVED_REPORT.md](docs/SAVED_REPORT.md) |
| `raceplan-gui` | Saved-results explorer (with new runs and the editor) | 6.3 below |
| `raceplan-watch` | Rerun a comparison every time your planner file changes | 6.3 below |
| `raceplan-generate` | Make and verify seeded maps and scenarios | [docs/SEED_MAPS.md](docs/SEED_MAPS.md) |
| `raceplan-benchmark` | Make and verify the functional fixed benchmark inputs | [docs/BENCHMARK.md](docs/BENCHMARK.md) |
| `raceplan-analyze` | Re-analyze saved results only | 6.1 below |

The Windows exe offers the same as `RacePlan.exe [gui]`, `RacePlan.exe watch …` and `RacePlan.exe generate …`.

### 6.1 One comparison: `raceplan-workflow`

Each new `--output-dir` gets `comparison.csv`, trajectory and path CSVs, a manifest, `analysis/`, `comparison.png` and
`workflow.json`.

<details>
<summary>Options, failure handling, re-analysis</summary>

```powershell
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --simulation-seeds 0 1 2 --output-dir results/raw/comparison
```

- PNG totals pool all seeds; the first seed's trajectory is drawn by default. `--report-seed 1` picks the drawn
  trajectory and `--baseline astar` the analysis baseline (default A*, else the first built-in). `--spacing 0.1` is the
  path sampling interval (m) for analysis.
- Input and seed errors are rejected before running. A failed phase stops later phases and keeps `failed_phase` and
  partial outputs in `workflow.json`; the same folder is never retried automatically. A complete `workflow.json` means
  processing finished, not that every planner reached the goal.
- Noise (`--steering-std-rad` …) and `--inflation-radius` can be set too (`--help`); per-module output options such as
  `--output` are not accepted.

To re-analyze saved results or draw a figure only:

```powershell
.\.venv\Scripts\raceplan-analyze.exe results/raw/comparison/comparison.csv --baseline astar --output-dir results/analysis/reanalysis
.\.venv\Scripts\python.exe -m raceplan.custom_report results/raw/comparison/comparison.csv --seed 1 --output results/figures/selected_seed.png
```

</details>

### 6.2 Several scenarios, seeded maps, benchmark

Run several scenarios from a suite YAML, make maps from seeds, and use the functional fixed benchmark inputs.

<details>
<summary>Command examples and rules</summary>

```powershell
# Example suite and HTML report
.\.venv\Scripts\raceplan-suite.exe examples/suite.yaml --output-dir results/raw/my_suite
.\.venv\Scripts\raceplan-report.exe results/raw/my_suite --output-dir results/reports/my_suite

# Make eight seeded maps, verify them and run them as a suite
.\.venv\Scripts\raceplan-generate.exe create staggered_windows --seeds 0:7 --output-dir generated/windows
.\.venv\Scripts\raceplan-generate.exe verify generated/windows
.\.venv\Scripts\raceplan-suite.exe generated/windows/suite.yaml --output-dir results/raw/windows
```

- **Suite**: relative paths are relative to the config file. A failed case keeps partial results and missing coverage,
  the next case runs, and the final exit code is nonzero.
- **Report**: `raceplan-report` takes a suite or a single workflow folder; open the generated `index.html` and share the
  whole report folder.
- **Seeded maps**: scattered islands, staggered walls with windows and narrow gates over a seed range. The same kind,
  values and seed always give byte-identical maps; a seed the default vehicle cannot pass is recorded as rejected, not redrawn.
- **Benchmark set v1**: three kinds at defaults, map seeds 500–503 (12 maps) and driving seeds 0–2, made by
  `raceplan-benchmark` and checked against pinned sha256 values. It is a **functional fixed input** for running planners
  under the same conditions, not a research held-out: no preregistration or independent review, and its numbers are not
  evidence for research claims.

</details>

### 6.3 The explorer and watch

`raceplan-gui` opens the runs under `results/raw`; `raceplan-watch` reruns a comparison every time a planner or steering
law file is saved.

<details>
<summary>Command examples, security and editor rules</summary>

```powershell
.\.venv\Scripts\raceplan-gui.exe                       # runs under results/raw (an empty folder is created if missing)
.\.venv\Scripts\raceplan-gui.exe results/raw/my_suite  # open one folder directly
.\.venv\Scripts\raceplan-gui.exe --window              # open in an Edge or Chrome app window (no tabs or address bar)
.\.venv\Scripts\raceplan-watch.exe examples/my_planner.py:MyPlanner --scenario scenarios/demo.yaml
```

- The explorer listens on this computer only (127.0.0.1) and never replans or redrives when showing saved results.
- `+ 새 실행` (new run), the editor and watch work only in the tab opened from the printed address (with `#token=…`);
  `--no-run` turns them off.
- New runs run in a separate process with a time limit and cancel, each in a new folder under `gui-runs/`. Several
  scenarios or nonzero noise make it a suite. `클래스 찾기` (find classes) only reads the file, never runs it.
- The editor opens local UTF-8 `.py` files up to 1 MiB, keeps their line endings (CRLF/LF) and BOM, and reports a
  conflict instead of overwriting a file another editor changed. It does not open UNC paths, files that are themselves
  links, or RacePlan's own files.
- `raceplan-watch` writes a new result under `results/raw/gui-runs/` on every save and prints reached counts per planner;
  an open explorer lists it within 3 s. `--once` runs once and reports completion in the exit code. Several scenarios
  and noise work too (e.g. `--scenario a.yaml --scenario b.yaml --seeds 11 12 13 --steering-std-rad 0.01`; see `--help`).
- Each run in the list shows its planner file version (first 8 characters of the sha256) and its watch run number.

</details>

## 7. Reading results carefully

Collision constraints differ between planners (driving collisions are judged by the shared simulator), planning times
are not independent per-seed measurements, and map difficulty is a display heuristic.

<details>
<summary>Details</summary>

- **Collisions**: every planner and drive uses the same `--inflation-radius` map, 0 m by default. Dijkstra and A\* search
  point grid connectivity while Hybrid A* checks the rotated vehicle footprint, so their search constraints differ;
  driving collisions are judged by the shared simulator.
- **Planning time**: each planner plans once and the plan is reused across driving seeds. `planning_time_ms` is the
  planner's report, `runner_planning_time_ms` the runner's measurement of the `plan()` call only (no loading, grid copy,
  result validation or driving). Neither is an independent per-seed measurement.
- **Cost column**: `path_cost_m` is a legacy name and cost definitions may differ by planner; actual path length is
  computed separately in analysis.
- **Seeds**: a scenario's `map_seed` records map provenance; `simulation_seed` drives the noise. Map format: [maps/README.md](maps/README.md).
- **Map difficulty**: the explorer's easy/normal/hard levels are heuristic display thresholds, not research results.
- Obstacle slow-down and recovery options are off by default. The final heading is informational and not part of reaching the goal.

</details>

## 8. Project structure

If you are reading the code for the first time, this order works well:

1. [`planners/base.py`](src/raceplan/planners/base.py): the contract every planner keeps (`name`, `plan()` → `PlannerResult`).
2. [`experiment.py`](src/raceplan/experiment.py): the core loop that reads a scenario, plans once per planner, drives each tracker and seed and writes CSVs.
3. [`analyze.py`](src/raceplan/analyze.py) → [`workflow.py`](src/raceplan/workflow.py): metrics from saved results only, and the one-command wrapper.
4. [`gui/server.py`](src/raceplan/gui/server.py) → [`gui/static/index.html`](src/raceplan/gui/static/index.html): the server that
   serves saved results as an API, and the UI (one HTML/JS file, no build step).

<details>
<summary>Folders</summary>

```text
raceplan/
├─ src/raceplan/          # the package
│  ├─ common/             # map reading (ROS map format), occupancy grid, vehicle, scenario and result types
│  ├─ planners/           # Planner base class, Dijkstra, A*, Hybrid A*, custom planner loading and execution (execution.py)
│  ├─ controllers/        # trackers: Pure Pursuit, steering laws (steering.py) on shared speed control, registry.py, user steering law loader
│  ├─ simulator/          # kinematic bicycle model, driving noise
│  ├─ experiment.py       # planner × tracker × seed comparison → comparison.csv, trajectories, paths, manifest
│  ├─ analyze.py          # analysis of saved results (analysis/: episodes, pairs, totals)
│  ├─ workflow.py         # run → analyze → draw in one command (raceplan-workflow)
│  ├─ suite.py            # multi-scenario runs (raceplan-suite)
│  ├─ report.py           # HTML report from saved results (raceplan-report); custom_report.py draws PNGs
│  ├─ seed_maps.py, generate.py, benchmark.py   # seeded maps and benchmark v1
│  ├─ gui/                # explorer: server.py (HTTP API), static/index.html (UI), jobs.py (new runs, watch),
│  │                      #   data.py (saved results), planner_files.py (editor), difficulty.py, export.py, run_compare.py
│  └─ research_*.py       # modules used by research runners (kept unchanged to reproduce sealed results)
├─ scenarios/  maps/      # example scenarios and maps
├─ examples/              # example planner (my_planner.py) and steering law (my_steering.py), research candidates, an example suite
├─ benchmarks/v1/         # functional benchmark suite settings
├─ tests/                 # pytest (CI on Windows and Ubuntu)
├─ docs/                  # feature and research docs; docs/dev/ holds internal work records
├─ packaging/             # Windows exe build (windows/), editor bundle build (editor/)
└─ results/               # research records; results/analysis/ is sealed by hashes (do not edit)
```

</details>

<details>
<summary>Files in a run's output folder</summary>

| File | Contents |
|---|---|
| `comparison.csv` | One row per episode: planner, tracker, outcome, tracking error, completion time, planning time, planning and tracker error details |
| `comparison_paths.csv`, `comparison_trajectory.csv` | Planned paths and driven trajectories (position, speed, steering over time) |
| `comparison_manifest.json` | Settings, input file and source sha256, Python and NumPy versions for reproduction |
| `analysis/` | Episode, paired and per-planner CSVs and `analysis.json` |
| `comparison.png`, `workflow.json` | Summary figure, phase status |

</details>

## 9. Development and contributing

```powershell
uv sync --locked --extra dev --extra mpc
uv run --locked --extra dev --extra mpc python -m pytest -q
```

| Document | Contents |
|---|---|
| [CONTRIBUTING](CONTRIBUTING.md) | Development setup, PR rules, research contribution process (Korean) |
| [CHANGELOG](CHANGELOG.md) | Changes per version |
| [SECURITY](SECURITY.md) | Security model (local server, token, running user code), reporting vulnerabilities |
| [docs/GUI_PLAN.md](docs/GUI_PLAN.md) | Explorer design and stage records (Korean) |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Overall plan and progress (Korean) |
| [docs/FEATURE_SCOPE.md](docs/FEATURE_SCOPE.md) | Feature scope and promotion rules for research candidates (Korean) |

<details>
<summary>CI, files not to edit, editor bundle, releases</summary>

- **Tests and CI**: GitHub Actions (`.github/workflows/ci.yml`) runs the full test suite and a package check on every
  push and PR on Windows (Python 3.13) and Ubuntu (3.11, 3.13), then builds the Windows `RacePlan.exe` zip (checking
  that the bundled sources are byte-identical to the checkout) and runs it: `watch --once` (Pure Pursuit, Stanley, MPC,
  the example steering law) plus the explorer API and report export. Run tests from a clone with full git history.
- **Files not to edit**: saved results under `results/analysis/`, dated research runners (`results/*_development.py`, …)
  and the plugins they reference by hash stay unchanged for research reproduction.
- **Editor bundle**: the built CodeMirror bundle is committed; rebuild with `cd packaging/editor; npm ci; node build.mjs`.
- **Releases**: version bump, CI, exe check and tag order are in [docs/RELEASING.md](docs/RELEASING.md) and
  [docs/WINDOWS_EXE.md](docs/WINDOWS_EXE.md) (Korean).

</details>

## 10. Research material

Candidates without confirmed benefit and versioned experiments are kept out of the basic guide. Research candidates such
as A* path post-processing and start lead-in rescue live in `examples/`; they did not pass the promotion rules in
held-out evaluations and are not built-in planners. Candidate development and evaluation follow preregistration →
independent review → one run → committed results ([research process](docs/COMMIT_PLAN.md),
[promotion rules](docs/FEATURE_SCOPE.md)). Prior work and RacePlan's position are in
[docs/LITERATURE_GAP.md](docs/LITERATURE_GAP.md), saved experiment results in [results/](results/README.md), and the
latest work status in [HANDOFF](docs/dev/HANDOFF.md) (internal record), all Korean.

## 11. References and open-source components

RacePlan uses 12 open-source projects as dependencies (no code copied in; only the editor bundle is included as a build
output), implements its algorithms from 10 algorithm, model and map-format references, and consulted 17 papers and
documents for the comparison design and research.

<details>
<summary>Open-source components (with licenses)</summary>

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
| [OSQP](https://osqp.org/) | QP solving for the MPC tracker (optional `mpc` dependency, included in the exe) | Apache-2.0 |
| [SciPy](https://scipy.org/) | sparse matrices used by OSQP (optional `mpc` dependency, included in the exe) | BSD-3-Clause |
| [Jinja2](https://jinja.palletsprojects.com/), [MarkupSafe](https://markupsafe.palletsprojects.com/) | imported by OSQP (included in the exe) | BSD-3-Clause |

</details>

<details>
<summary>Algorithm and model references (implemented in this repository from their descriptions)</summary>

- E. W. Dijkstra, "A note on two problems in connexion with graphs," *Numerische Mathematik* 1, 1959.
- P. E. Hart, N. J. Nilsson, B. Raphael, "A Formal Basis for the Heuristic Determination of Minimum Cost Paths,"
  *IEEE Trans. Systems Science and Cybernetics* 4(2), 1968. (A*)
- D. Dolgov, S. Thrun, M. Montemerlo, J. Diebel, "Path Planning for Autonomous Vehicles in Unknown Semi-structured
  Environments," *IJRR* 29(5), 2010. (Hybrid A*)
- R. C. Coulter, "Implementation of the Pure Pursuit Path Tracking Algorithm," CMU-RI-TR-92-01, 1992.
- G. M. Hoffmann, C. J. Tomlin, M. Montemerlo, S. Thrun, "Autonomous Automobile Trajectory Tracking for Off-Road Driving:
  Controller Design, Experimental Validation and Racing," *American Control Conference*, 2007. (Stanley)
- J. M. Snider, "Automatic Steering Methods for Autonomous Automobile Path Tracking," CMU-RI-TR-09-08, 2009. (adaptive Pure Pursuit, LQR)
- B. Paden, M. Čáp, S. Z. Yong, D. Yershov, E. Frazzoli, "A Survey of Motion Planning and Control Techniques for
  Self-driving Urban Vehicles," *IEEE Trans. Intelligent Vehicles* 1(1), 2016. (rear-wheel feedback, LQR, MPC)
- B. Stellato, G. Banjac, P. Goulart, A. Bemporad, S. Boyd, "OSQP: an operator splitting solver for quadratic programs,"
  *Mathematical Programming Computation* 12(4), 2020. (QP solving in MPC)
- R. Rajamani, *Vehicle Dynamics and Control*, Springer. (kinematic bicycle model)
- Maps are read in the ROS `map_server` format (yaml + grayscale image, occupancy thresholds).

</details>

<details>
<summary>Papers and material consulted for the comparison design and research (no code taken)</summary>

Used for comparison and analysis methods and the prior-work review in [docs/LITERATURE_GAP.md](docs/LITERATURE_GAP.md) (Korean).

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

</details>

**Development tools**: Anthropic's AI coding assistant Claude (Claude Code) was used in development; commits written
with it carry `Co-Authored-By: Claude`.

## 12. License

MIT. See [LICENSE](LICENSE). Third-party notices are listed in section 11 and shipped in the exe's `licenses/` folder.
