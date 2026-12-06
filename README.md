<p align="center"><strong>한국어</strong> | <a href="README.en.md">English</a></p>

# RacePlan

[![CI](https://github.com/wobeen/raceplan/actions/workflows/ci.yml/badge.svg)](https://github.com/wobeen/raceplan/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/wobeen/raceplan)](https://github.com/wobeen/raceplan/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**같은 차량·같은 추종기·같은 잡음에서 경로계획 알고리즘만 바꿔 실제로 달려 보고 비교하는 2D 주행 시뮬레이터입니다.**
Dijkstra, A*, Hybrid A*와 직접 만든 플래너를 한 번에 돌리고, 계획 경로와 실제 주행 결과를 저장해 브라우저 탐색기로 비교합니다.

![RacePlan 탐색기: 리더보드, 지도 위 동시 주행, Inspector](docs/images/guide/04-results.webp)

> 라이선스는 [MIT](LICENSE)입니다. 참고한 논문과 사용한 오픈소스는
> [11. 참고자료와 사용한 오픈소스](#11-참고자료와-사용한-오픈소스)에 모두 적었습니다.
> ▶ 표시가 있는 줄은 눌러서 펼치는 자세한 내용입니다.

## 목차

- [1. 프로젝트 소개](#1-프로젝트-소개)
- [2. 빠른 시작](#2-빠른-시작)
- [3. 사용 방법 (화면 순서)](#3-사용-방법-화면-순서)
- [4. 핵심 개념과 용어](#4-핵심-개념과-용어)
- [5. 내 플래너와 추종기](#5-내-플래너와-추종기)
- [6. 명령줄로 쓰기](#6-명령줄로-쓰기)
- [7. 결과를 읽을 때 주의할 점](#7-결과를-읽을-때-주의할-점)
- [8. 프로젝트 구조](#8-프로젝트-구조)
- [9. 개발과 기여](#9-개발과-기여)
- [10. 연구 자료](#10-연구-자료)
- [11. 참고자료와 사용한 오픈소스](#11-참고자료와-사용한-오픈소스)
- [12. 라이선스](#12-라이선스)

## 1. 프로젝트 소개

경로계획 알고리즘 비교는 보통 planner마다 추종기·충돌 모델·종료 조건이 달라서, 차이가 **경로 때문인지 제어 때문인지**
가르기 어렵습니다. RacePlan은 **planner만 바꾸고 나머지는 모두 고정**합니다. 같은 지도, 같은 차량(운동학 자전거 모델,
직사각형 차체 충돌), 같은 추종기(기본 Pure Pursuit 조향 + PID 속도), 같은 잡음 seed로 폐루프 주행을 시키고 모든 결과를
파일로 남깁니다. 거꾸로 같은 경로를 추종기만 바꿔 비교할 수도 있습니다([5.2](#52-추종기-고르기와-내-조향-규칙)).

```mermaid
flowchart LR
    S["① 시나리오<br/>지도·출발·목표"] --> P["② 계획<br/>planner.plan()"]
    P --> D["③ 주행<br/>추종기(기본 Pure Pursuit)·PID<br/>자전거 모델·잡음"]
    D --> R["④ 판정·저장<br/>도달·충돌·시간 초과<br/>CSV·manifest"]
    R --> E["⑤ 비교<br/>탐색기·분석·리포트"]
```

- **같은 조건 비교**: 기본 planner 3종과 내 플래너, 추종기 6종과 내 조향 규칙을 같은 지도·seed로 돌리고 도달·충돌·추종 오차·여유·계획 시간을 기록합니다.
- **저장 결과 탐색기**: 리더보드, 지도 위 동시 재생, 짝비교, 실행 간 비교, HTML 리포트. 편집기와 watch로 고치며 다시 비교합니다.
- **실험 넓히기와 재현성**: 여러 시나리오 일괄 실행, seed로 만드는 지도, 설정·소스 해시를 담은 manifest, Windows·Ubuntu CI.

**효용과 한계**: ROS·Gazebo를 대신하지 않고, 그 앞에서 알고리즘을 빠르고 공정하게 걸러 내는 도구입니다. 계획 지표로는
안 보이는 차이를 실제 주행으로 드러내고([연구 결과](docs/LITERATURE_GAP.md)), 같은 seed면 같은 궤적·판정이 나오며 실제
시간보다 빨리 돕니다. 운동학 모델만 있고 센서·동역학이 없어 실차로 그대로 옮겨진다는 근거는 없고, 추종기 기본 게인은
개발용 지도에서 한 번 정한 값입니다([추종기 안내](docs/TRACKERS.md)).

## 2. 빠른 시작

### A. Python으로 설치 (권장, Windows·macOS·Linux, Python 3.11 이상)

소스를 받습니다(Git이 있으면 `git clone https://github.com/wobeen/raceplan.git`, 없으면
[최신 릴리스](https://github.com/wobeen/raceplan/releases/latest)의 **Source code (zip)** 파일을 받아 풀기). 받은 폴더에서:

```powershell
cd raceplan
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[mpc]"
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --simulation-seeds 0 1 2 --output-dir results/raw/comparison
.\.venv\Scripts\raceplan-gui.exe
```

마지막 명령이 브라우저에 탐색기를 엽니다(`Ctrl+C`로 끔). 예제 시나리오를 쓰므로 받은 폴더 안에서 실행하고, macOS·Linux에서는
`.\.venv\Scripts\X.exe` 대신 `.venv/bin/X`를 씁니다.

<details>
<summary>실행 화면 보기 (터미널 출력과 열린 탐색기)</summary>

새 폴더에서 위 명령을 차례로 실행한 실제 출력입니다(내려받기 진행 줄 등은 줄였고, 줄인 곳은 표시했습니다).

![pip 설치부터 탐색기 실행까지의 PowerShell 출력](docs/images/guide/pip-1-terminal.webp)

방금 돌린 첫 비교(`comparison`)가 리더보드·에피소드 표·지도 위 주행으로 바로 보이고, 왼쪽 위 `+ 새 실행`으로 다음 비교를
돌립니다. 이어지는 화면은 [3. 사용 방법](#3-사용-방법-화면-순서)에 있습니다.

![pip으로 설치한 뒤 열린 탐색기](docs/images/guide/pip-2-explorer.webp)

</details>

<details>
<summary>설치 옵션 (MPC 없이, 개발용, 소스 없이 명령만, PyPI)</summary>

- `[mpc]`는 MPC 추종기용 선택 의존성(OSQP·SciPy)입니다. 빼고 `"."`만 설치하면 MPC만 이유와 함께 고를 수 없게 표시됩니다.
- 개발·테스트까지 하려면 `".[dev,mpc]"`, 잠긴 의존성으로는 `uv sync --locked --python 3.13 --extra dev --extra mpc --no-editable`.
- 소스를 받지 않고 명령만 설치할 수도 있습니다: `pip install "raceplan[mpc] @ git+https://github.com/wobeen/raceplan@v0.4.0"`(Git 필요).
  이때는 예제 시나리오가 없으니 자기 시나리오 파일을 쓰거나 `raceplan-generate`로 지도·시나리오를 만들어 씁니다(6.2).
- PyPI(`pip install raceplan`)에는 아직 올리지 않았습니다(절차는 [docs/RELEASING.md](docs/RELEASING.md)).

</details>

### B. Python 없이 바로 써 보기 (Windows exe)

[최신 릴리스](https://github.com/wobeen/raceplan/releases/latest)에서 `RacePlan-<버전>-windows-x64.zip`과 `.sha256`을 받아
해시를 확인하고 압축을 푼 뒤 `RacePlan.exe`를 더블클릭합니다. 서명되지 않은 파일이라 SmartScreen이 막으면
"추가 정보 → 실행"을 누릅니다. 자세한 내용은 [Windows exe 안내](docs/WINDOWS_EXE.md)에 있습니다.

> exe는 개발 PC와 CI(매 push마다 빌드한 exe로 실제 비교 실행)에서만 확인했고, Python이 없는 다른 PC에서는 아직 확인하지
> 못했습니다. **실행되지 않거나 오류가 나면 A(Python 설치)를 쓰세요.** 증상을 [이슈](https://github.com/wobeen/raceplan/issues)로
> 알려 주시면 고칩니다.

## 3. 사용 방법 (화면 순서)

실제 화면 13장을 네 묶음으로 나눴습니다. Windows `RacePlan.exe`와 `raceplan-gui`는 같은 화면입니다.

### 3.1 첫 비교 돌리기

탐색기 열기 → `+ 새 실행`에서 시나리오·planner·seed 고르기 → 실행 → 결과(리더보드·에피소드 표·지도·Inspector) 보기.

<details>
<summary>화면 1–4 보기</summary>

**1. 탐색기 열기.** `RacePlan.exe`를 더블클릭하거나 `raceplan-gui`를 실행하면 브라우저에 탐색기가 열립니다. 처음에는
저장된 실행이 없습니다. 왼쪽 위 `+ 새 실행`을 누릅니다.

![1. 처음 연 탐색기](docs/images/guide/01-start.webp)

**2. 비교 조건 고르기.** 시나리오(지도), 내장 planner, 추종기, 주행 seed, 노이즈를 고릅니다. 내 플래너 파일 경로를 넣고
`클래스 찾기`로 클래스를 체크합니다. 플래너 코드가 이 컴퓨터에서 실행된다는 안내를 읽고 `이 파일들을 신뢰합니다`를
체크한 뒤 `실행`을 누릅니다.

![2. 새 비교 실행 대화상자](docs/images/guide/02-new-run.webp)

**3. 실행 진행.** 별도 프로세스에서 계획·주행 → 분석 → 그림 순서로 돌고, 단계와 로그가 보입니다. `실행 취소`로 멈출 수 있습니다.

![3. 실행 중](docs/images/guide/03-running.webp)

**4. 결과 보기.** 끝나면 새 결과가 자동으로 열립니다. 리더보드(도달 수, 추종 오차, 계획 시간), 에피소드 표(추종 오차·완료
시간·최소 여유), 지도 위 동시 주행, Inspector(고른 에피소드의 지표, 시계열, 기준 planner 대비 차이)가 한 화면에 있습니다.
열 이름에 마우스를 올리면 지표 설명이 나옵니다. 아래 타임라인의 `재생`이나 드래그로 시각을 옮기고, 에피소드 표의 행이나
왼쪽 planner를 눌러 Inspector에 띄웁니다.

![4. 결과 탐색](docs/images/guide/04-results.webp)

</details>

### 3.2 같은 실행 안에서 planner 비교하기

`비교` 탭에서 같은 seed끼리 기준(A*) 대비 차이(Paired Δ·산점도)를 보고, 두 planner를 나란히 재생합니다.

<details>
<summary>화면 5–6 보기</summary>

**5. 짝비교.** 위쪽 `비교` 탭의 Paired Δ는 같은 seed 쌍에서 기준(A*) 대비 지표 차이를 planner별 점으로 보여 줍니다.
산점도 보기도 있습니다.

![5. 비교 분석: Paired Δ](docs/images/guide/05-compare.webp)

**6. 나란히 재생.** 두 planner를 같은 시간축·같은 축척으로 나란히 재생합니다.

![6. 나란히 재생](docs/images/guide/06-side-by-side.webp)

</details>

### 3.3 플래너를 고치며 다시 비교하기

편집기로 고치고 저장할 때마다 watch로 다시 실행 → `실행 비교`로 고치기 전·후 비교 → 오류가 나면 오류 행으로 바로 이동.

<details>
<summary>화면 7–10 보기</summary>

**7. 편집기로 고치고 watch로 다시 실행.** 위쪽 `편집기`에서 플래너 파일을 열어 고치고 `Ctrl+S`로 저장합니다.
`이 파일로 새 실행`에서 watch를 켜 두면 저장할 때마다 같은 조건으로 다시 실행합니다. 이 예에서는 예제 플래너가
Hybrid A*를 부르도록 바꿔 저장했습니다.

![7. 편집기와 watch](docs/images/guide/07-editor-watch.webp)

**8. 고치기 전·후 비교.** `실행 비교` 탭은 지금 연 실행(B)과 같은 조건의 직전 실행(A)을 짝지어 비교합니다. 표는 ① 각 실행의
도달 수, ② 같은 seed로 짝지은 에피소드(둘 다 도달·한쪽만 도달·둘 다 실패), ③ 둘 다 도달한 짝의 지표 변화(B − A, 초록은
좋아짐·빨강은 나빠짐)로 나뉘고, 열 이름에 마우스를 올리면 설명이 나옵니다. planner 행을 누르면 seed별 결과가 아래에 보입니다.
이 예에서는 바꾼 `my_planner`가 3/3 도달에서 0/3(모두 계획 오류)으로 떨어진 것이 바로 보입니다. 추종기만 다른 두 실행은
"추종기 A → B"로 비교됩니다.

![8. 실행 비교](docs/images/guide/08-run-compare.webp)

**9. 오류 위치.** 플래너가 예외를 내면 Inspector에 오류 종류·메시지와 내 코드의 파일·행이 보입니다. 아래 "지도 난이도 ·
차량 기준"을 펼치면 병목 폭·여유·곡률 같은 지표가 나옵니다(표시용 기준이며 연구 결과가 아님).

![9. 계획 오류와 지도 난이도](docs/images/guide/09-error.webp)

**10. 오류 행으로 이동.** `편집기에서 열기`를 누르면 그 파일이 열리고 오류가 난 행으로 갑니다.

![10. 편집기에서 오류 행](docs/images/guide/10-error-editor.webp)

</details>

### 3.4 실험을 넓히고 결과 공유하기

시나리오 여러 개(suite)나 seed로 만든 지도로 한 번에 돌리고, `리포트 ↓`로 HTML 한 파일을 내려받아 공유합니다.

<details>
<summary>화면 11–13과 명령줄 요약 그림 보기</summary>

**11. 여러 시나리오(suite).** 새 실행에서 시나리오를 2개 이상 고르면 suite로 실행되고, planner × case 도달 행렬과 전체
합계로 열립니다. 행렬 칸을 누르면 그 case로 들어갑니다. case가 12개를 넘으면 행렬은 쪽으로 나눠 보입니다.

![11. suite 전체 보기](docs/images/guide/11-suite.webp)

**12. seed로 지도 생성.** 새 실행의 지도를 "seed로 지도 생성"으로 바꾸면 지도 종류와 seed 범위로 지도를 만들어 바로 suite로 실행합니다.

![12. seed로 지도 생성](docs/images/guide/12-seed-maps.webp)

**13. 리포트 내보내기.** 위쪽 coverage 옆 `리포트 ↓`로 그림까지 들어간 HTML 파일 하나를 내려받아 공유합니다(저장 결과
폴더에는 아무것도 쓰지 않음). 아래는 내려받은 리포트를 연 화면입니다.

![13. 내려받은 HTML 리포트](docs/images/guide/13-report.webp)

명령줄의 `raceplan-workflow`는 같은 비교를 요약 그림(`comparison.png`)으로도 남깁니다.

![명령줄 요약 그림](docs/images/comparison.webp)

</details>

## 4. 핵심 개념과 용어

**planner**가 경로를 내고 **추종기**가 그 경로를 따라 주행합니다. planner 하나 × 추종기 하나 × 주행 seed 하나의 주행 한 번이
**에피소드**이고, 같은 seed끼리 짝지어 비교합니다(**Paired Δ**).

<details>
<summary>용어 15개 보기</summary>

| 용어 | 뜻 |
|---|---|
| planner | 지도·출발·목표를 받아 경로를 내는 알고리즘. 기본 `dijkstra`, `astar`, `hybrid_astar`와 사용자 플래너 |
| 추종기 (tracker) | 계획 경로를 따라가도록 조향·가속을 정하는 제어기. 기본 `pure_pursuit`, 그 밖의 내장 5종과 사용자 조향 규칙 |
| 시나리오 | 지도 파일, 출발·목표 자세, seed, 계획 시간 제한을 담은 YAML(`scenarios/`). 추종기는 실행 옵션(`--trackers`)으로 고름 |
| 주행 seed | 주행 잡음(초기 위치·방향, 조향, 속도 측정)의 난수 seed. 같은 seed면 모든 planner가 같은 잡음을 받음 |
| 에피소드 | planner 하나 × 추종기 하나 × seed 하나의 주행 한 번 |
| 결과 | 도달(충돌 없이 후륜 축 중심이 목표 0.5 m 안), 충돌, 시간 초과, 계획 실패(경로 없음 등), 계획 오류(사용자 플래너 예외), 추종 오류(사용자 조향 규칙 예외) |
| 추종 오차 (RMSE) | 실제 궤적이 계획 경로에서 벗어난 정도의 RMSE(m). 작을수록 좋음 |
| 완료 시간 | 목표에 도달하기까지 걸린 시간(s) |
| 최소 여유 (clearance) | 주행 중 차체와 장애물 사이 가장 가까운 거리(m). 클수록 안전 |
| 계획 시간 | 보고값(planner가 낸 값)과 실측값(실행기가 `plan()` 호출만 잰 값), ms |
| 기준 planner (baseline) | 짝비교의 기준. 기본은 `astar` |
| Paired Δ | 같은 seed의 두 에피소드 지표 차이. planner 비교는 planner − 기준 planner(같은 추종기), 추종기 비교는 추종기 − 기준 추종기(같은 planner) |
| suite / case | 여러 시나리오를 한 번에 돌리는 실행 / 그 안의 시나리오 하나 |
| watch | 플래너 파일을 저장할 때마다 같은 조건으로 다시 실행하는 모드 |
| 실행 비교 A / B | 서로 다른 두 실행(예: 고치기 전·후)을 같은 case·seed끼리 짝지은 비교. B − A |

</details>

## 5. 내 플래너와 추종기

### 5.1 내 플래너

[examples/my_planner.py](examples/my_planner.py)를 복사해 `name`과 `plan()`을 구현하고, 탐색기 `+ 새 실행`에 파일 경로를
넣거나 명령줄에서 `--custom-planner examples/my_planner.py:MyPlanner`로 지정합니다.

```python
from raceplan.planners import AStarPlanner
from raceplan.planners.base import Planner


class MyPlanner(Planner):
    @property
    def name(self):
        return 'my_planner'          # 결과에 쓰일 이름(다른 planner와 겹치지 않게)

    def plan(self, grid, start, goal, *, timeout_s=None):
        # grid: 점유 격자, start·goal: Pose2D(x, y, yaw; m·rad)
        # 반환: PlannerResult(status, path=Path(poses, cost), expanded_nodes, planning_time_s)
        return AStarPlanner().plan(grid, start, goal, timeout_s=timeout_s)
```

<details>
<summary>명령 예와 규칙(오류 처리, 시간 제한)</summary>

```powershell
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --custom-planner examples/my_planner.py:MyPlanner --simulation-seeds 0 1 2 --output-dir results/raw/custom
```

- `--planners astar hybrid_astar`로 기본 planner를 고르고, `--custom-planner`를 반복해 여러 사용자 플래너를 넣을 수 있습니다.
- 사용자 파일은 Python 코드로 그대로 실행됩니다. 신뢰하는 파일만 쓰세요.
- `plan()`의 예외나 잘못된 반환값은 그 planner의 모든 seed에 `planning_error`와 원인(종류·메시지·사용자 코드 위치
  `planning_error_location`)으로 기록되고, 나머지 비교는 계속됩니다. import·설정 오류와 내장 planner의 버그는 실행을 멈춥니다.
- 사용자 플래너의 시간 제한(`timeout_s`)은 구현이 지켜야 적용됩니다.
- 인터페이스·설정·실패 처리의 자세한 규칙은 [사용자 플래너 안내](docs/CUSTOM_PLANNER_COMPARISON.md)에 있습니다.

</details>

### 5.2 추종기 고르기와 내 조향 규칙

모든 planner 경로를 여러 추종기로 같은 seed에서 주행해 비교합니다. 경로는 planner마다 한 번만 계획해 추종기끼리 공유하므로,
추종기 사이의 차이는 주행에서만 생깁니다.

| 이름(`--trackers`) | 방식 |
|---|---|
| `pure_pursuit` | 고정 전방 주시점(0.8 m) 기하 추종. 기본값 |
| `stanley` | 앞바퀴 기준 방향 오차 + 횡오차 보정, 정지 출발에서도 유한하도록 저속 완화항 |
| `adaptive_pure_pursuit` | 속도에 비례하는 주시 거리 |
| `rear_wheel_feedback` | 후륜 기준 곡률 피드백 |
| `lqr` | 횡오차·방향 오차 모델의 이산 LQR + 경로 곡률 앞먹임 |
| `mpc` | 조향과 가속을 함께 정하는 제약 MPC(OSQP). Python 설치에는 `[mpc]`가 필요하고, Windows exe에는 들어 있음 |

```powershell
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --planners astar hybrid_astar --trackers pure_pursuit stanley lqr --simulation-seeds 0 1 2 --output-dir results/raw/trackers
```

<details>
<summary>공정성 규칙, 게인 바꾸기, 내 조향 규칙</summary>

- MPC를 뺀 추종기는 조향만 다르고, 속도 제어(PID·목표 속도·접근 감속)는 같은 코드 하나를 씁니다. MPC는 같은 목표 속도를 따르되 가속을 스스로 정합니다.
- 추종기가 둘 이상이면 짝비교를 "planner 비교(같은 추종기)"와 "추종기 비교(같은 planner, 기준은 첫 추종기 또는 `--baseline-tracker`)" 중에서 고릅니다.
- 게인은 `--tracker-config trackers.yaml`(예: `stanley: {gain: 2.0}`)로 바꿉니다. 기본 게인과 고른 근거는 [추종기 안내](docs/TRACKERS.md)에 있습니다.
- 내 조향 규칙은 [examples/my_steering.py](examples/my_steering.py)를 복사해 `name`과 `steer()`를 구현하고 `--custom-tracker examples/my_steering.py:MySteering`으로 넣습니다.
  `steer()`의 예외나 유한하지 않은 값은 그 에피소드를 `tracker_error`(종류·메시지·코드 위치)로 남기고, 나머지 비교는 계속됩니다.
- 탐색기의 `+ 새 실행`에서도 추종기를 고르고 조향 규칙 파일을 넣을 수 있습니다. suite YAML에서는 `trackers`, `custom_trackers`, `tracker_config`, `baseline_tracker` 키를 씁니다.

</details>

## 6. 명령줄로 쓰기

| 명령 | 하는 일 | 안내 |
|---|---|---|
| `raceplan-workflow` | 비교 실행 → 저장 결과 분석 → PNG를 한 번에 | 아래 6.1 |
| `raceplan-suite` | YAML로 여러 시나리오를 차례로 실행하고 합계를 냄 | [docs/SUITE.md](docs/SUITE.md) |
| `raceplan-report` | 저장된 실행이나 suite로 HTML 리포트 생성 | [docs/SAVED_REPORT.md](docs/SAVED_REPORT.md) |
| `raceplan-gui` | 저장 결과 탐색기(새 실행·편집기 포함) | 아래 6.3 |
| `raceplan-watch` | 플래너 파일을 저장할 때마다 다시 비교 | 아래 6.3 |
| `raceplan-generate` | seed로 지도·시나리오 생성, 검증 | [docs/SEED_MAPS.md](docs/SEED_MAPS.md) |
| `raceplan-benchmark` | 기능용 고정 벤치마크 입력 생성·검증 | [docs/BENCHMARK.md](docs/BENCHMARK.md) |
| `raceplan-analyze` | 저장된 결과만 다시 분석 | 아래 6.1 |

Windows exe에서는 같은 기능을 `RacePlan.exe [gui]`, `RacePlan.exe watch …`, `RacePlan.exe generate …`로 씁니다.

### 6.1 한 번 비교하기: `raceplan-workflow`

새 `--output-dir`마다 `comparison.csv`, 궤적·경로 CSV, manifest, `analysis/`, `comparison.png`, `workflow.json`이 생깁니다.

<details>
<summary>옵션과 실패 처리, 다시 분석하기</summary>

```powershell
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --simulation-seeds 0 1 2 --output-dir results/raw/comparison
```

- PNG의 집계는 전체 seed 기준이고, 기본으로 첫 seed의 궤적을 그립니다. `--report-seed 1`로 그릴 궤적, `--baseline astar`로
  분석 기준을 고릅니다(생략하면 A*, A*가 없으면 첫 기본 planner). `--spacing 0.1`은 분석 경로 샘플 간격(m)입니다.
- 입력·seed 오류는 실행 전에 거부합니다. 단계가 실패하면 뒤 단계를 멈추고 `workflow.json`의 `failed_phase`와 부분 산출물을
  남깁니다. 같은 폴더를 자동으로 다시 시도하지 않습니다. `workflow.json`의 complete는 처리 완료이지 모든 planner의 도달이 아닙니다.
- 잡음(`--steering-std-rad` 등)과 `--inflation-radius`도 지정할 수 있습니다(`--help`). `--output` 같은 개별 모듈의 출력 인자는 받지 않습니다.

저장된 결과만 다시 분석하거나 그림을 만들 때:

```powershell
.\.venv\Scripts\raceplan-analyze.exe results/raw/comparison/comparison.csv --baseline astar --output-dir results/analysis/reanalysis
.\.venv\Scripts\python.exe -m raceplan.custom_report results/raw/comparison/comparison.csv --seed 1 --output results/figures/selected_seed.png
```

</details>

### 6.2 여러 시나리오, 지도 생성, 벤치마크

suite YAML로 여러 시나리오를 돌리고, seed로 지도를 만들며, 기능용 고정 벤치마크 입력을 씁니다.

<details>
<summary>명령 예와 규칙</summary>

```powershell
# 예제 suite 실행과 HTML 리포트
.\.venv\Scripts\raceplan-suite.exe examples/suite.yaml --output-dir results/raw/my_suite
.\.venv\Scripts\raceplan-report.exe results/raw/my_suite --output-dir results/reports/my_suite

# seed로 지도 8개를 만들고 검증한 뒤 suite로 실행
.\.venv\Scripts\raceplan-generate.exe create staggered_windows --seeds 0:7 --output-dir generated/windows
.\.venv\Scripts\raceplan-generate.exe verify generated/windows
.\.venv\Scripts\raceplan-suite.exe generated/windows/suite.yaml --output-dir results/raw/windows
```

- **suite**: 상대 경로는 설정 파일 기준입니다. 실패한 case는 부분 결과와 누락 coverage를 남기고 다음 case로 넘어가며, 마지막에
  0이 아닌 종료 코드를 돌려줍니다.
- **리포트**: `raceplan-report`는 suite와 단일 workflow 폴더를 모두 받습니다. 만든 `index.html`을 열고, 리포트 폴더 전체를 공유합니다.
- **seed 지도**: 흩어진 섬·엇갈린 벽과 창·좁은 통로(gate)를 seed 범위로 만듭니다. 같은 종류·값·seed면 바이트까지 같은 지도이고,
  기본 차량이 지나갈 길이 없는 seed는 다시 뽑지 않고 거부로 기록합니다.
- **표준 벤치마크 세트 v1**: 3종 기본값·지도 seed 500–503(12 지도)·주행 seed 0–2를 `raceplan-benchmark`로 만들고 고정 sha256과
  대조합니다. 같은 조건에서 planner를 돌려 보기 위한 **기능용 고정 입력**입니다. 연구 held-out이 아니며 사전 등록·독립 검토를
  거치지 않았고, 수치는 연구 주장의 근거가 아닙니다.

</details>

### 6.3 탐색기와 watch

`raceplan-gui`는 `results/raw` 아래 실행들을 열고, `raceplan-watch`는 플래너·조향 규칙 파일을 저장할 때마다 다시 비교합니다.

<details>
<summary>명령 예와 보안·편집기 규칙</summary>

```powershell
.\.venv\Scripts\raceplan-gui.exe                       # results/raw 아래 실행들(없으면 빈 폴더를 만들어 시작)
.\.venv\Scripts\raceplan-gui.exe results/raw/my_suite  # 폴더 하나를 바로 열기
.\.venv\Scripts\raceplan-gui.exe --window              # Edge·Chrome 앱 창(탭·주소창 없음)으로 열기
.\.venv\Scripts\raceplan-watch.exe examples/my_planner.py:MyPlanner --scenario scenarios/demo.yaml
```

- 탐색기는 이 컴퓨터(127.0.0.1)에서만 접속되고, 저장된 결과를 볼 때는 계획이나 주행을 다시 하지 않습니다.
- `+ 새 실행`, 편집기, watch는 명령이 열거나 출력한 주소(`#token=…` 포함)로 연 탭에서만 쓸 수 있습니다. `--no-run`은 이 기능들을 끕니다.
- 새 실행은 별도 프로세스에서 시간 제한·취소와 함께 돌고, 결과는 `gui-runs/` 아래 새 폴더에 쌓입니다. 시나리오를 여러 개 고르거나
  노이즈를 0보다 크게 주면 suite로 실행됩니다. `클래스 찾기`는 파일을 읽기만 하고 실행하지 않습니다.
- 편집기는 이 PC의 UTF-8 `.py` 파일(1 MiB 이하)만 엽니다. 저장할 때 줄 끝(CRLF/LF)과 BOM을 유지하고, 다른 편집기가 바꾼 파일은
  덮어쓰지 않고 충돌을 알립니다. UNC 경로, 그 자체가 링크인 파일, RacePlan 자체 파일은 열지 않습니다.
- `raceplan-watch`는 저장할 때마다 `results/raw/gui-runs/`에 새 결과를 만들고 planner별 도달 수를 출력합니다. 열어 둔 탐색기
  목록에는 3초 안에 나타납니다. `--once`는 한 번만 실행하고 완료 여부를 종료 코드로 돌려줍니다. 여러 시나리오와 노이즈도 됩니다
  (예: `--scenario a.yaml --scenario b.yaml --seeds 11 12 13 --steering-std-rad 0.01`, 옵션은 `--help`).
- 목록의 각 실행에는 사용자 플래너 파일 버전(sha256 앞 8자리)과 watch 회차가 붙습니다.

</details>

## 7. 결과를 읽을 때 주의할 점

충돌 제약은 planner마다 다르고(주행 충돌은 공통 시뮬레이터가 판정), 계획 시간은 seed별 독립 측정이 아니며, 지도 난이도는
표시용 기준입니다.

<details>
<summary>자세히 보기</summary>

- **충돌 판정**: 모든 planner와 주행은 같은 `--inflation-radius` 지도를 쓰며 기본값은 0 m입니다. Dijkstra·A\*는 점의 격자 연결성,
  Hybrid A*는 회전한 차량 footprint로 탐색하므로 탐색 단계의 충돌 제약은 서로 다릅니다. 실제 주행 충돌은 공통 시뮬레이터가 판정합니다.
- **계획 시간**: 계획은 planner마다 한 번 실행해 여러 주행 seed에 재사용합니다. `planning_time_ms`는 planner 보고값,
  `runner_planning_time_ms`는 `plan()` 호출만 잰 실측값입니다(로딩·지도 복사·결과 검증·주행 제외). 둘 다 seed별 독립 측정이 아닙니다.
- **비용 열**: `path_cost_m`은 예전 열 이름이며 planner마다 비용 정의가 다를 수 있습니다. 실제 경로 길이는 분석에서 따로 계산합니다.
- **seed**: 시나리오의 `map_seed`는 지도 생성 출처 기록, `simulation_seed`는 주행 잡음에 씁니다. 지도 형식은 [maps/README.md](maps/README.md).
- **지도 난이도**: 탐색기의 쉬움·보통·어려움은 화면 표시용 경험 기준이며 연구 결과가 아닙니다.
- 기본 실행에서 장애물 감속·회복 옵션은 꺼져 있습니다. 최종 방향은 참고값이며 도달 판정에 쓰지 않습니다.

</details>

## 8. 프로젝트 구조

코드를 처음 읽는다면 이 순서를 권합니다.

1. [`planners/base.py`](src/raceplan/planners/base.py): 모든 planner가 지키는 계약(`name`, `plan()` → `PlannerResult`).
2. [`experiment.py`](src/raceplan/experiment.py): 시나리오를 읽고 planner마다 한 번 계획한 뒤 추종기·seed마다 주행해 CSV로 남기는 중심 루프.
3. [`analyze.py`](src/raceplan/analyze.py) → [`workflow.py`](src/raceplan/workflow.py): 저장 결과만으로 지표를 계산하고 한 명령으로 묶는 부분.
4. [`gui/server.py`](src/raceplan/gui/server.py) → [`gui/static/index.html`](src/raceplan/gui/static/index.html): 저장 결과를
   API로 내주는 서버와 화면(빌드 도구 없는 HTML/JS 한 파일).

<details>
<summary>폴더 구성</summary>

```text
raceplan/
├─ src/raceplan/          # 패키지
│  ├─ common/             # 지도 읽기(ROS map 형식)·점유 격자·차량·시나리오·결과 타입
│  ├─ planners/           # Planner 기반 클래스, Dijkstra·A*·Hybrid A*, 사용자 플래너 로더·실행(execution.py)
│  ├─ controllers/        # 추종기: Pure Pursuit, 조향 규칙(steering.py)과 공통 종방향, registry.py, 사용자 조향 규칙 로더
│  ├─ simulator/          # 운동학 자전거 모델, 주행 잡음
│  ├─ experiment.py       # planner × 추종기 × seed 비교 실행 → comparison.csv·궤적·경로·manifest
│  ├─ analyze.py          # 저장 결과 분석(analysis/: 에피소드·짝비교·집계)
│  ├─ workflow.py         # 실행 → 분석 → 그림을 한 번에(raceplan-workflow)
│  ├─ suite.py            # 여러 시나리오 일괄 실행(raceplan-suite)
│  ├─ report.py           # 저장 결과 HTML 리포트(raceplan-report), custom_report.py는 PNG
│  ├─ seed_maps.py, generate.py, benchmark.py   # seed 지도 생성·검증, 벤치마크 v1
│  ├─ gui/                # 탐색기: server.py(HTTP API), static/index.html(화면), jobs.py(새 실행·watch),
│  │                      #   data.py(저장 결과 읽기), planner_files.py(편집기), difficulty.py, export.py, run_compare.py
│  └─ research_*.py       # 연구 runner가 쓰는 모듈(봉인 결과 재현용, 동작을 바꾸지 않음)
├─ scenarios/  maps/      # 예제 시나리오와 지도
├─ examples/              # 사용자 플래너(my_planner.py)·조향 규칙(my_steering.py) 예제, 연구용 후보, suite 예제
├─ benchmarks/v1/         # 기능용 벤치마크 suite 설정
├─ tests/                 # pytest(CI에서 Windows·Ubuntu)
├─ docs/                  # 기능·연구 문서, docs/dev/는 내부 작업 기록
├─ packaging/             # Windows exe 빌드(windows/), 편집기 번들 빌드(editor/)
└─ results/               # 연구 결과 기록. results/analysis/는 해시로 봉인됨(수정 금지)
```

</details>

<details>
<summary>실행 결과 폴더의 파일</summary>

| 파일 | 내용 |
|---|---|
| `comparison.csv` | 에피소드마다 한 행: planner·추종기·결과, 추종 오차, 완료 시간, 계획 시간, 계획·추종 오류 정보 |
| `comparison_paths.csv`, `comparison_trajectory.csv` | 계획 경로와 실제 궤적(시각별 위치·속도·조향) |
| `comparison_manifest.json` | 설정, 입력 파일·소스 sha256, Python·NumPy 버전 등 재현 정보 |
| `analysis/` | 에피소드·짝비교·planner별 집계 CSV와 `analysis.json` |
| `comparison.png`, `workflow.json` | 요약 그림, 단계별 상태 |

</details>

## 9. 개발과 기여

```powershell
uv sync --locked --extra dev --extra mpc
uv run --locked --extra dev --extra mpc python -m pytest -q
```

| 문서 | 내용 |
|---|---|
| [CONTRIBUTING](CONTRIBUTING.md) | 개발 환경, PR 규칙, 연구 기여 절차 |
| [CHANGELOG](CHANGELOG.md) | 버전별 변경 |
| [SECURITY](SECURITY.md) | 보안 모델(로컬 서버·토큰·사용자 코드 실행), 취약점 제보 |
| [docs/GUI_PLAN.md](docs/GUI_PLAN.md) | 탐색기 설계와 단계별 기록 |
| [docs/ROADMAP.md](docs/ROADMAP.md) | 전체 계획과 진척 |
| [docs/FEATURE_SCOPE.md](docs/FEATURE_SCOPE.md) | 기능 범위, 연구 후보의 승격 기준 |

<details>
<summary>CI, 건드리지 않는 파일, 편집기 번들, 릴리스</summary>

- **테스트와 CI**: GitHub Actions(`.github/workflows/ci.yml`)가 push·PR마다 Windows(Python 3.13)와 Ubuntu(3.11·3.13)에서 전체
  테스트, 패키지 검사를 돌리고 Windows용 `RacePlan.exe` zip을 빌드합니다(번들의 소스가 checkout과 바이트 단위로 같은지 검사).
  빌드한 exe로 `watch --once`(Pure Pursuit·Stanley·MPC·예제 조향 규칙)와 탐색기 API·리포트 내보내기를 실제로 실행해 봅니다.
  테스트는 전체 git 이력이 있는 clone에서 돌려야 합니다.
- **건드리지 않는 파일**: `results/analysis/` 아래 저장 결과, 날짜가 붙은 연구 runner(`results/*_development.py` 등)와 그 runner가
  해시로 참조하는 플러그인은 연구 재현을 위해 고치지 않습니다.
- **편집기 번들**: CodeMirror 번들은 빌드 결과를 커밋해 둡니다. 다시 만들 때는 `cd packaging/editor; npm ci; node build.mjs`.
- **릴리스**: 버전 올리기, CI, exe 확인, 태그 순서는 [docs/RELEASING.md](docs/RELEASING.md)와 [docs/WINDOWS_EXE.md](docs/WINDOWS_EXE.md).

</details>

## 10. 연구 자료

효과가 확인되지 않은 후보와 버전별 실험은 기본 사용 안내에서 뺐습니다. A* 경로 후처리, 출발 lead-in 구제 같은 사용자 플래너
후보는 `examples/`에 연구용으로 두었고, held-out 평가에서 승격 기준을 넘지 못해 기본 planner가 아닙니다. 후보 개발·평가는
사전 등록 → 독립 검토 → 1회 실행 → 결과 커밋 순서를 따릅니다([연구 절차](docs/COMMIT_PLAN.md), [승격 기준](docs/FEATURE_SCOPE.md)).
선행연구와 RacePlan의 위치는 [선행연구와 연구 공백](docs/LITERATURE_GAP.md), 저장된 실험 결과는 [결과 폴더](results/README.md),
최신 작업 상태는 [HANDOFF](docs/dev/HANDOFF.md)(내부 작업 기록)에 있습니다.

## 11. 참고자료와 사용한 오픈소스

오픈소스 12개를 의존성으로 쓰고(코드는 복사하지 않음, 편집기 번들만 빌드 결과 포함), 알고리즘·모델 문헌과 지도 형식 10개를
참고해 직접 구현했으며, 비교 설계와 연구에 논문·자료 17개를 참고했습니다.

<details>
<summary>함께 쓰는 오픈소스 (라이선스 포함)</summary>

| 이름 | 용도 | 라이선스 |
|---|---|---|
| [NumPy](https://numpy.org/) | 격자·궤적 계산 | BSD-3-Clause |
| [Pillow](https://python-pillow.org/) | 지도 이미지 읽기, PNG 그림 | MIT-CMU(HPND) |
| [PyYAML](https://pyyaml.org/) | 시나리오·지도 설정 | MIT |
| [CodeMirror 6](https://codemirror.net/) | 탐색기 편집기 패널. `src/raceplan/gui/static/vendor/`에 빌드 번들과 패키지별 고지(`codemirror.LICENSES.txt`) 포함 | MIT |
| [esbuild](https://esbuild.github.io/) | CodeMirror 번들 빌드(개발용) | MIT |
| [pytest](https://pytest.org/) | 테스트(개발용) | MIT |
| [PyInstaller](https://pyinstaller.org/) | Windows exe 빌드. exe의 `licenses/`에 고지 포함 | GPL-2.0(부트로더 예외) |
| [uv](https://github.com/astral-sh/uv) | 잠긴 의존성 설치·패키지 빌드(개발용) | MIT·Apache-2.0 |
| [OSQP](https://osqp.org/) | MPC 추종기의 QP 풀이(선택 의존성 `mpc`, exe에 포함) | Apache-2.0 |
| [SciPy](https://scipy.org/) | OSQP가 쓰는 희소 행렬(선택 의존성 `mpc`, exe에 포함) | BSD-3-Clause |
| [Jinja2](https://jinja.palletsprojects.com/), [MarkupSafe](https://markupsafe.palletsprojects.com/) | OSQP가 불러오는 의존성(exe에 포함) | BSD-3-Clause |

</details>

<details>
<summary>알고리즘과 모델 참고문헌 (설명을 참고해 이 저장소에서 구현)</summary>

- E. W. Dijkstra, "A note on two problems in connexion with graphs," *Numerische Mathematik* 1, 1959.
- P. E. Hart, N. J. Nilsson, B. Raphael, "A Formal Basis for the Heuristic Determination of Minimum Cost Paths,"
  *IEEE Trans. Systems Science and Cybernetics* 4(2), 1968. (A*)
- D. Dolgov, S. Thrun, M. Montemerlo, J. Diebel, "Path Planning for Autonomous Vehicles in Unknown Semi-structured
  Environments," *IJRR* 29(5), 2010. (Hybrid A*)
- R. C. Coulter, "Implementation of the Pure Pursuit Path Tracking Algorithm," CMU-RI-TR-92-01, 1992.
- G. M. Hoffmann, C. J. Tomlin, M. Montemerlo, S. Thrun, "Autonomous Automobile Trajectory Tracking for Off-Road Driving:
  Controller Design, Experimental Validation and Racing," *American Control Conference*, 2007. (Stanley)
- J. M. Snider, "Automatic Steering Methods for Autonomous Automobile Path Tracking," CMU-RI-TR-09-08, 2009. (적응 Pure Pursuit, LQR)
- B. Paden, M. Čáp, S. Z. Yong, D. Yershov, E. Frazzoli, "A Survey of Motion Planning and Control Techniques for
  Self-driving Urban Vehicles," *IEEE Trans. Intelligent Vehicles* 1(1), 2016. (후륜 피드백, LQR, MPC)
- B. Stellato, G. Banjac, P. Goulart, A. Bemporad, S. Boyd, "OSQP: an operator splitting solver for quadratic programs,"
  *Mathematical Programming Computation* 12(4), 2020. (MPC의 QP 풀이)
- R. Rajamani, *Vehicle Dynamics and Control*, Springer. (운동학 자전거 모델)
- ROS `map_server` 지도 형식(yaml + 흑백 이미지, 점유 임계값 규칙)을 따라 지도를 읽습니다.

</details>

<details>
<summary>비교 설계와 연구에 참고한 논문·자료 (코드는 가져오지 않음)</summary>

비교·분석 방법과 연구 공백 정리에 참고했습니다. 자세한 비교는 [선행연구와 연구 공백](docs/LITERATURE_GAP.md)에 있습니다.

- PathBench: 고전·학습 planner 통합 벤치마크, https://arxiv.org/abs/2203.03092
- Benchmarking Metric Ground Navigation(BARN): 환경 난이도 지표, https://arxiv.org/abs/2008.13315
- F1TENTH survey and benchmarks, https://arxiv.org/abs/2402.18558
- Improved Analytic Expansions in Hybrid A*, https://doi.org/10.3390/app12125999
- Path-Tracking Hybrid A* (+ MPC), https://arxiv.org/abs/2411.14086
- Directional Guidance and Segment Weighting for Hybrid A*, https://doi.org/10.3390/app152212298
- Hybrid A* with Lemming Optimization, https://doi.org/10.3390/app15147734
- Integrated Planning and Tracking Evaluation, https://doi.org/10.1109/ISCAIT69154.2026.11477394
- Continuous-Curvature Planning and Control (같은 NMPC로 경로 기하 비교), https://arxiv.org/abs/2405.06290
- Adaptive Voronoi Corridor Hybrid A*, https://doi.org/10.1109/ISCER70245.2026.11681029
- Ackermann 차량의 planner × controller 비교, https://arxiv.org/abs/2611.24800
- ROSNavBench: planner–controller 쌍 순위, https://www.mdpi.com/2218-6581/15/10/186
- 측정 축 위 agent별 실패 경계 추정, https://arxiv.org/abs/2611.06453
- 추종 오차를 고려한 좁은 수로 계획, https://arxiv.org/abs/2611.37054
- 차량-controller 쌍의 경로 실행 확률 예측, https://arxiv.org/abs/2611.09270
- Nav2 costmap 해상도와 주행 성공, https://arxiv.org/abs/2609.12971
- Nav2 inflation layer 문서(팽창 반경 관행), https://docs.nav2.org/lyrical/configuration_and_development/configuration_guide/core_servers/costmap_2d/costmap_plugins/inflation ,
  navigation2 issue #4314, https://github.com/ros-navigation/navigation2/issues/4314

</details>

**개발 도구**: 개발에 Anthropic의 AI 코딩 보조 도구 Claude(Claude Code)를 사용했습니다. 함께 작성한 커밋에는
`Co-Authored-By: Claude`가 표시되어 있습니다.

## 12. 라이선스

MIT. [LICENSE](LICENSE)를 참고하세요. 함께 배포하는 제3자 고지는 위 11절과 exe의 `licenses/` 폴더에 있습니다.
