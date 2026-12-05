<p align="center"><strong>한국어</strong> | <a href="README.en.md">English</a></p>

# RacePlan

[![CI](https://github.com/wobeen/raceplan/actions/workflows/ci.yml/badge.svg)](https://github.com/wobeen/raceplan/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/wobeen/raceplan)](https://github.com/wobeen/raceplan/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Dijkstra, A*, Hybrid A*와 직접 만든 플래너를 같은 지도·차량·제어 조건에서
비교하는 2D 주행 시뮬레이터입니다. 계획 경로와 실제 주행 결과를 함께 저장하고, 브라우저 탐색기로 비교합니다.

> 라이선스는 [MIT](LICENSE)입니다. 참고한 논문과 사용한 오픈소스는 아래
> [참고자료와 사용한 오픈소스](#참고자료와-사용한-오픈소스)에 모두 적었습니다.

## 프로젝트 소개

경로계획 알고리즘을 비교한 결과는 보통 planner마다 추종기·충돌 모델·종료 조건이 달라서, 차이가 경로 때문인지
제어 때문인지 가르기 어렵습니다. RacePlan은 **planner만 바꾸고 나머지는 모두 고정**합니다. 같은 지도, 같은
차량(자전거 모델, 직사각형 차체 충돌), 같은 추종기(Pure Pursuit 조향 + PID 속도), 같은 잡음 seed로 폐루프 주행을
시키고, 계획 경로·실제 궤적·지표(도달, 충돌, 시간 초과, 추종 오차, clearance, 계획 시간)를 저장합니다.

- **비교 실행**: 기본 3종(Dijkstra, A*, Hybrid A*)과 사용자 플래너(`plan()` 하나만 구현)를 같은 seed로 비교
- **저장 결과 탐색기**: 리더보드, 에피소드 표, 지도 위 동시 재생, 시계열, 짝비교(Paired Δ·산점도), 실행 간 비교
- **플래너 개발 루프**: 탐색기 안 편집기, 저장할 때마다 다시 실행하는 watch, 오류가 난 행으로 바로 이동
- **일괄 실행과 지도 생성**: 여러 시나리오 suite, seed로 만드는 지도, 기능용 벤치마크 세트, HTML 리포트
- **배포**: Python 없이 쓰는 Windows `RacePlan.exe`, CI(Windows·Ubuntu)

## 사용 방법 (화면 순서)

설치하지 않아도 사용 흐름을 볼 수 있게 실제 화면을 순서대로 담았습니다. Windows `RacePlan.exe`와 Python 설치판의
`raceplan-gui`는 같은 화면입니다.

**1. 탐색기 열기.** `RacePlan.exe`를 더블클릭하거나 `raceplan-gui`를 실행하면 브라우저에 탐색기가 열립니다. 처음에는
저장된 실행이 없습니다. 왼쪽 위 `+ 새 실행`을 누릅니다.

![1. 처음 연 탐색기](docs/images/guide/01-start.webp)

**2. 비교 조건 고르기.** 시나리오(지도), 내장 planner, 주행 seed, 노이즈를 고릅니다. 내 플래너 파일 경로를 넣고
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

**5. 짝비교.** 위쪽 `비교` 탭의 Paired Δ는 같은 seed 쌍에서 기준(A*) 대비 지표 차이를 planner별 점으로 보여 줍니다.
산점도 보기도 있습니다.

![5. 비교 분석: Paired Δ](docs/images/guide/05-compare.webp)

**6. 나란히 재생.** 두 planner를 같은 시간축·같은 축척으로 나란히 재생합니다.

![6. 나란히 재생](docs/images/guide/06-side-by-side.webp)

**7. 편집기로 고치고 watch로 다시 실행.** 위쪽 `편집기`에서 플래너 파일을 열어 고치고 `Ctrl+S`로 저장합니다.
`이 파일로 새 실행`에서 watch를 켜 두면 저장할 때마다 같은 조건으로 다시 실행합니다. 이 예에서는 예제 플래너가
Hybrid A*를 부르도록 바꿔 저장했습니다.

![7. 편집기와 watch](docs/images/guide/07-editor-watch.webp)

**8. 고치기 전·후 비교.** `실행 비교` 탭은 지금 연 실행(B)과 같은 조건의 직전 실행(A)을 짝지어 비교합니다. 표는 ① 각 실행의
도달 수, ② 같은 seed로 짝지은 에피소드(둘 다 도달·한쪽만 도달·둘 다 실패), ③ 둘 다 도달한 짝의 지표 변화(B − A, 초록은
좋아짐·빨강은 나빠짐)로 나뉘고, 열 이름에 마우스를 올리면 설명이 나옵니다. planner 행을 누르면 seed별 결과가 아래에 보입니다.
이 예에서는 바꾼 `my_planner`가 3/3 도달에서 0/3(모두 계획 오류)으로 떨어진 것이 바로 보입니다.

![8. 실행 비교](docs/images/guide/08-run-compare.webp)

**9. 오류 위치.** 플래너가 예외를 내면 Inspector에 오류 종류·메시지와 내 코드의 파일·행이 보입니다. 아래 "지도 난이도 ·
차량 기준"을 펼치면 병목 폭·여유·곡률 같은 지표가 나옵니다(표시용 기준이며 연구 결과가 아님).

![9. 계획 오류와 지도 난이도](docs/images/guide/09-error.webp)

**10. 오류 행으로 이동.** `편집기에서 열기`를 누르면 그 파일이 열리고 오류가 난 행으로 갑니다.

![10. 편집기에서 오류 행](docs/images/guide/10-error-editor.webp)

**11. 여러 시나리오(suite).** 새 실행에서 시나리오를 2개 이상 고르면 suite로 실행되고, planner × case 도달 행렬과 전체
합계로 열립니다. 행렬 칸을 누르면 그 case로 들어갑니다.

![11. suite 전체 보기](docs/images/guide/11-suite.webp)

**12. seed로 지도 생성.** 새 실행의 지도를 "seed로 지도 생성"으로 바꾸면 지도 종류와 seed 범위로 지도를 만들어 바로 suite로 실행합니다.

![12. seed로 지도 생성](docs/images/guide/12-seed-maps.webp)

**13. 리포트 내보내기.** 위쪽 coverage 옆 `리포트 ↓`로 그림까지 들어간 HTML 파일 하나를 내려받아 공유합니다. 아래는
내려받은 리포트를 연 화면입니다.

![13. 내려받은 HTML 리포트](docs/images/guide/13-report.webp)

명령줄의 `raceplan-workflow`는 같은 비교를 요약 그림(`comparison.png`)으로도 남깁니다.

![명령줄 요약 그림](docs/images/comparison.webp)

## 빠른 시작

- **Windows, Python 없이**: [최신 릴리스](https://github.com/wobeen/raceplan/releases/latest)에서
  `RacePlan-<버전>-windows-x64.zip`을 받아 `.sha256`으로 해시를 확인하고 압축을 푼 뒤 `RacePlan.exe`를 더블클릭합니다.
  브라우저에 탐색기가 열리고 `+ 새 실행`으로 첫 비교를 돌립니다([설치·사용 안내](docs/WINDOWS_EXE.md)).
- **Python 3.11 이상**: 저장소를 clone해 설치하고 데모를 돌린 뒤 탐색기를 엽니다(아래 "설치와 실행"에 자세히).

```powershell
git clone https://github.com/wobeen/raceplan.git
cd raceplan
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[dev]"
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --simulation-seeds 0 1 2 --output-dir results/raw/comparison
.\.venv\Scripts\raceplan-gui.exe
```

macOS·Linux에서는 `.\.venv\Scripts\X.exe` 대신 `.venv/bin/X`를 씁니다. 변경 내역은 [CHANGELOG](CHANGELOG.md),
기여 방법은 [CONTRIBUTING](CONTRIBUTING.md), 보안 제보는 [SECURITY](SECURITY.md)를 봅니다.

## 기본 기능

- 기본 3종 및 사용자 플래너의 동일 seed 비교
- Pure Pursuit·PID·자전거 모델과 차량 직사각형 충돌 검사
- 도달·충돌·timeout·계획 실패, 추종 오차·경로 길이·clearance 분석
- 요약·경로·전체 궤적 CSV, 설정·소스 hash manifest, 결과 PNG

성공은 충돌 없이 후륜 축 중심이 목표 위치 0.5m 이내에 진입하는 것입니다.
최종 방향은 참고값입니다. 기본 실행의 장애물 감속·회복 옵션은 비활성입니다.

## 설치와 실행

Windows PowerShell에서 Python 3.11 이상을 사용합니다. 저장소 루트에서 새 가상환경을
만들고, 데모 한 건과 예제 suite를 실행한 뒤 저장된 suite로 HTML 리포트를 만듭니다.

```powershell
git clone https://github.com/wobeen/raceplan.git
cd raceplan
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[dev]"
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --simulation-seeds 0 1 2 --output-dir results/raw/comparison
.\.venv\Scripts\raceplan-suite.exe examples/suite.yaml --output-dir results/raw/my_suite
.\.venv\Scripts\raceplan-report.exe results/raw/my_suite --output-dir results/reports/my_suite
```

`uv`로 잠긴 의존성을 설치하려면 위 두 설치 명령 대신
`uv sync --locked --python 3.13 --extra dev --no-editable`을 실행합니다.
예제의 지도·시나리오·설정·사용자 플래너 파일은 저장소에서 읽습니다.

PyPI 패키지는 준비만 되어 있고 아직 올리지 않았습니다. 올린 뒤에는 `python -m pip install raceplan`으로 실행 명령과
GUI를 설치할 수 있습니다(예제 지도·시나리오는 저장소에 있음). 배포 절차는 [docs/RELEASING.md](docs/RELEASING.md)를 봅니다.

`raceplan-workflow`는 비교 실행, 저장 결과 분석, PNG 생성을 한 명령으로 처리합니다.
새 실행에는 새 `--output-dir`을 지정합니다. 폴더에 `comparison.csv`, 경로·궤적 CSV와
manifest, `analysis/`, `comparison.png`, 단계별 상태를 기록한 `workflow.json`이 생깁니다.

PNG의 집계는 전체 seed 기준이며 기본 첫 seed의 궤적을 표시합니다.
`--report-seed 1`로 표시할 궤적, `--baseline astar`로 분석 기준을 선택합니다.
기준을 생략하면 선택된 A*, A*가 없으면 첫 baseline을 사용합니다. `--spacing 0.1`은
분석 경로 샘플 간격(m)입니다. 잡음과 `--inflation-radius` 옵션도 기존 실행기와 같습니다.

입력·seed 오류는 가능한 실행 전에 거부합니다. 사용자 플래너를 두 번 import하지 않도록
사용자 baseline 이름은 실행 완료 manifest에서 확인합니다. 단계가 실패하면 후속 단계를
멈추고 `workflow.json`의 `failed_phase`와 부분 산출물을 보존합니다. 같은 폴더의 자동
재시도는 하지 않습니다. `--output` 같은 개별 모듈 출력 인자는 통합 명령에서 받지 않습니다.

저장 결과만 다시 분석하거나 PNG를 만들 때는 개별 명령을 사용합니다.

```powershell
.\.venv\Scripts\raceplan-analyze.exe results/raw/comparison/comparison.csv --baseline astar --output-dir results/analysis/reanalysis
.\.venv\Scripts\python.exe -m raceplan.custom_report results/raw/comparison/comparison.csv --seed 1 --output results/figures/selected_seed.png
```

`raceplan-report`는 저장된 단일 workflow 폴더도 받습니다. 생성한 `index.html`을 열고
리포트 폴더 전체를 공유할 수 있습니다. 실패·누락 coverage와 통계 분모, 대표 선정
규칙은 [저장 리포트 안내](docs/SAVED_REPORT.md)를 참고하세요.

## 저장 결과 탐색기

저장된 결과를 브라우저에서 직접 살펴봅니다. 인자가 없으면 `results/raw` 아래의 실행을
찾고(폴더가 없으면 빈 폴더를 만들어 시작), 폴더 하나를 지정해 바로 열 수도 있습니다. 저장된 결과를 볼 때는 계획이나 주행을
다시 실행하지 않으며 이 컴퓨터(127.0.0.1)에서만 접속됩니다. `Ctrl+C`로 종료합니다.

```powershell
.\.venv\Scripts\raceplan-gui.exe results/raw/my_suite
```

명령이 열거나 출력한 주소(`#token=…` 포함)로 열면 `+ 새 실행`으로 새 비교를 별도
프로세스에서 실행할 수 있습니다(시간 제한·취소, 결과는 `gui-runs/` 아래 새 폴더).
시나리오를 여러 개 고르거나 노이즈를 0보다 크게 주면 아래 "여러 시나리오 일괄 실행"과 같은
suite로 실행하고, 결과는 모든 case 합계 보기로 열립니다. 사용자 플래너 파일 경로를 넣고
"클래스 찾기"를 누르면 파일 안의 Planner 클래스를 체크박스로 고를 수 있습니다(파일을 읽기만
하고 실행하지 않음). watch를 켜면 파일을 저장할 때마다 같은 조건으로 다시 실행합니다. 지도를 "seed로 지도 생성"으로
바꾸면 종류·seed 범위로 지도를 만들어 바로 suite로 실행합니다(아래 "seed로 지도 생성").
`--no-run`은 실행 기능을 끕니다. 같은 일을 터미널에서 하려면:

```powershell
.\.venv\Scripts\raceplan-watch.exe examples/my_planner.py:MyPlanner --scenario scenarios/demo.yaml
.\.venv\Scripts\raceplan-watch.exe examples/my_planner.py:MyPlanner --scenario a.yaml --scenario b.yaml --seeds 11 12 13 --steering-std-rad 0.01
```

저장할 때마다 `results/raw/gui-runs/`에 새 결과를 만들고 planner별 도달 수를 출력합니다
(suite면 완료된 case 합계와 실패 case). 탐색기를 열어 두면 목록에 3초 안에 나타납니다. `--once`는
한 번만 실행하고 완료 여부를 종료 코드로 돌려줍니다. 노이즈 옵션은 `--help`에 있습니다. 플래너 파일의
코드는 이 컴퓨터에서 그대로 실행되니 신뢰하는 파일만 쓰세요.

열린 실행(단일 실행 또는 suite)은 위쪽 coverage 옆 `리포트 ↓`로 `raceplan-report`와 같은 보고서를 이미지까지 넣은 HTML 파일
하나로 내려받아 공유할 수 있습니다(저장 결과 폴더에는 아무것도 쓰지 않음).

목록의 각 실행에는 사용자 플래너 파일 버전(sha256 앞 8자리)과 watch 회차가 붙습니다. "실행 비교" 탭은 지금 연 실행을
고른 실행(기본: 같은 조건의 직전 실행)과 저장 결과로 비교합니다. 같은 시나리오·지도 파일이고 조건이 같은 case의 공통
seed만 짝짓고, planner별 도달 수 변화와 둘 다 도달한 쌍의 지표 차이(B − A)를 보여 줍니다.

위쪽의 `편집기`는 사용자 플래너 파일을 탐색기 안에서 열어 고치고 저장합니다(CodeMirror 6, Python 강조). 전체 경로를 적어
`열기`하거나, `새 파일`로 그 경로에 예제(`examples/my_planner.py`)를 복사해 시작합니다(이미 있는 파일은 덮어쓰지 않음).
`Ctrl+S`로 저장하며 줄 끝(CRLF/LF)과 BOM은 원래 파일대로 둡니다. 연 뒤 다른 편집기가 파일을 바꿨으면 덮어쓰지 않고
충돌을 알립니다(다시 열기 또는 덮어쓰기 선택). 저장만으로는 실행하지 않고, 켜 둔 watch가 그 파일을 보고 있으면 watch가 다시
실행합니다. `이 파일로 새 실행`은 그 파일을 고른 새 실행 창을 열고, 실행이 문법 오류 등으로 실패하면 `오류 N행으로 이동`이
나타납니다. 토큰 주소로 연 탭에서만 쓸 수 있고(`--no-run`이면 꺼짐), 이 PC의 UTF-8 `.py` 파일(1 MiB 이하)만 엽니다.
UNC 경로(네트워크 공유), 그 자체가 링크인 파일, RacePlan 자체 파일은 열지 않습니다.

사용자 플래너의 `plan()`이 예외를 내면 Inspector에 오류 종류·메시지와 함께 사용자 코드의 위치(파일·행)가 보이고, `편집기에서
열기`로 그 행으로 바로 갑니다(결과 CSV의 `planning_error_location` 열). case를 열고 Inspector 아래 "지도 난이도 · 차량 기준"을 펼치면
병목 폭과 차폭 대비, 최소 측면 여유, 필요 곡률과 최대 곡률 대비, 우회 비율, 점유율이 보입니다(저장된 지도·차량으로 계산,
쉬움·보통·어려움은 화면 표시용 경험 기준이며 연구 결과가 아님). case가 12개를 넘는 suite의 행렬은 쪽으로 나눠 보입니다.
`--window`를 주면 Edge·Chrome의 앱 창(탭·주소창 없음)으로 엽니다(없으면 기본 브라우저).

Python 없이 쓰려면 Windows용 `RacePlan.exe` 배포판(zip)을 씁니다. 설치·실행·빌드는
[Windows exe 안내](docs/WINDOWS_EXE.md)를 참고하세요.

## 여러 시나리오 일괄 실행

YAML의 공통 설정으로 case별 workflow를 순차 실행하고 episodes/planning/paired 및
전체·시나리오별 집계 CSV를 만듭니다. 상대경로는 설정 파일 기준입니다. 실패 case는
부분 결과와 누락 coverage를 남기고 일반 오류 후 다음 case를 진행하며 최종 nonzero를
반환합니다. [설정·출력·중단 정책](docs/SUITE.md)을 참고하세요.

## seed로 지도 생성

흩어진 섬·엇갈린 벽과 창·좁은 통로(gate) 지도와 시나리오를 seed 범위로 만듭니다. 같은 종류·값·seed면 언제나
바이트까지 같은 지도이고, 기본 차량이 지나갈 길이 없는 seed는 다시 뽑지 않고 거부로 기록합니다. 모든 seed가
통과하면 `suite.yaml`도 만들어 바로 일괄 실행할 수 있습니다. 규칙·값·종료 코드는 [seed 지도 생성](docs/SEED_MAPS.md)을
참고하세요.

```powershell
.\.venv\Scripts\raceplan-generate.exe create staggered_windows --seeds 0:7 --output-dir generated/windows
.\.venv\Scripts\raceplan-generate.exe verify generated/windows
.\.venv\Scripts\raceplan-suite.exe generated/windows/suite.yaml --output-dir results/raw/windows
```

**표준 벤치마크 세트 v1**: 3종 기본값·지도 seed 500–503(12 지도)·주행 seed 0–2를 `raceplan-benchmark`로 만들고 고정
sha256과 대조합니다. 같은 조건에서 planner를 돌려 보기 위한 기능용 고정 입력입니다. 연구 held-out이 아니며 사전 등록·독립
검토를 거치지 않았고, 수치는 연구 주장의 근거가 아닙니다. 명령과 한계는 [표준 벤치마크 세트](docs/BENCHMARK.md)를 참고하세요.

## 사용자 플래너

[examples/my_planner.py](examples/my_planner.py)를 복사해 `Planner`의
`name`과 `plan(grid, start, goal, *, timeout_s=None)`을 구현합니다.
예제는 연결 확인용 A* 위임 코드입니다. 반환값은 `PlannerResult`이며,
성공 경로는 월드 좌표 미터와 radian을 사용하는 `Pose2D` 목록입니다.

```powershell
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --custom-planner examples/my_planner.py:MyPlanner --simulation-seeds 0 1 2 --output-dir results/raw/custom
```

`--planners astar hybrid_astar`로 baseline을 선택하고 `--custom-planner`를
반복해 여러 사용자 플래너를 추가할 수 있습니다. 이름은 서로 달라야 합니다.
사용자 파일은 Python 코드로 실행되므로 신뢰할 수 있는 파일을 지정합니다.
인터페이스·설정·실패 처리는 [사용자 플래너 안내](docs/CUSTOM_PLANNER_COMPARISON.md)를 참고하세요.
사용자 `plan`의 일반 예외나 잘못된 반환값은 모든 seed에 `planning_error`와 원인
유형·message를 기록하고 나머지 비교를 계속합니다. 긴 진단은 truncation 표시와 함께
저장 길이를 제한합니다. import/config 오류와 내부 baseline 버그는 실행을 중단하며
`KeyboardInterrupt`·`SystemExit`도 계획 실패로 바꾸지 않습니다.
`workflow.json`의 complete는 실행·분석·그림 처리 완료이며 모든 플래너의 도달을 뜻하지 않습니다.

## 비교 조건과 해석

모든 플래너와 주행은 같은 `--inflation-radius` 지도를 사용하며 기본값은 0m입니다.
Dijkstra/A*는 점의 격자 연결성, Hybrid A*는 회전한 차량 footprint를 검사합니다.
탐색의 충돌 제약은 서로 다르며 실제 주행 충돌은 공통 시뮬레이터로 평가합니다.

계획은 플래너당 한 번 실행해 여러 주행 seed에 재사용합니다. `planning_time_ms`는
플래너 자체 보고값, `runner_planning_time_ms`는 실행기가 plan 호출만 실측한 wall time입니다.
로딩·지도 복사·결과 검증·주행 시간은 실측 계획시간에 포함하지 않습니다. 두 시간 모두
같은 plan을 seed에 재사용한 값이며 seed별 독립 측정이 아닙니다. 구 batch의 실측값은 n/a입니다.
`path_cost_m`은 기존 컬럼명이며
플래너별 비용 정의가 다를 수 있습니다. 실제 경로 길이는 분석에서 별도로 계산합니다.
사용자 플래너의 timeout은 구현이 협조해야 적용됩니다.

시나리오 YAML의 지도 경로는 시나리오 파일 기준입니다. `map_seed`는 지도 생성
출처 기록, `simulation_seed`는 주행 잡음에 사용합니다. 지도 형식은
[maps/README.md](maps/README.md)를 참고하세요.

## 개발과 연구 자료

테스트는 설치 후 `.\.venv\Scripts\python.exe -m pytest -q`로 실행합니다. GitHub Actions(`.github/workflows/ci.yml`)가
push·PR마다 Windows(Python 3.13)와 Ubuntu(3.11·3.13)에서 전체 테스트를 돌리고, 테스트가 통과하면 Windows용
`RacePlan.exe` zip을 빌드해 산출물로 올립니다(번들의 RacePlan 소스가 checkout과 바이트 단위로 같은지 빌드가 검사).

효과가 확인되지 않은 후보와 버전별 실험은 기본 사용 안내에서 제외했습니다.
A* 경로 후처리와 출발 lead-in 구제 같은 사용자 플래너 후보는 `examples/`에 연구용으로 두었습니다.
held-out 평가에서 승격 기준을 넘지 못해 기본 플래너가 아닙니다.
후보 개발·평가는 사전 등록 → 독립 검토 → 1회 실행 → 결과 커밋 순서를 따릅니다
([연구 절차](docs/COMMIT_PLAN.md), [승격 기준](docs/FEATURE_SCOPE.md)).
연구 기능의 상태·보존 이유·이전 문서 위치는 [기능 범위](docs/FEATURE_SCOPE.md),
저장된 실험 결과는 [결과 폴더](results/README.md),
최신 작업 상태와 다음 작업 후보는 [HANDOFF](docs/dev/HANDOFF.md)(내부 작업 기록)를 참고하세요.

## 참고자료와 사용한 오픈소스

**함께 쓰는 오픈소스** (저장소에 코드를 복사하지 않고 의존성으로 설치. 편집기 번들만 빌드 결과를 포함)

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

**알고리즘과 모델 참고문헌** (설명을 참고해 이 저장소에서 구현)

- E. W. Dijkstra, "A note on two problems in connexion with graphs," *Numerische Mathematik* 1, 1959.
- P. E. Hart, N. J. Nilsson, B. Raphael, "A Formal Basis for the Heuristic Determination of Minimum Cost Paths,"
  *IEEE Trans. Systems Science and Cybernetics* 4(2), 1968. (A*)
- D. Dolgov, S. Thrun, M. Montemerlo, J. Diebel, "Path Planning for Autonomous Vehicles in Unknown Semi-structured
  Environments," *IJRR* 29(5), 2010. (Hybrid A*)
- R. C. Coulter, "Implementation of the Pure Pursuit Path Tracking Algorithm," CMU-RI-TR-92-01, 1992.
- R. Rajamani, *Vehicle Dynamics and Control*, Springer. (운동학 자전거 모델)
- ROS `map_server` 지도 형식(yaml + 흑백 이미지, 점유 임계값 규칙)을 따라 지도를 읽습니다.

**비교 설계와 연구에 참고한 논문·자료** (코드는 가져오지 않음. 비교·분석 방법과 연구 공백 정리에 참고, 자세한 비교는
[선행연구와 연구 공백](docs/LITERATURE_GAP.md))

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

**개발 도구**: 개발에 Anthropic의 AI 코딩 보조 도구 Claude(Claude Code)를 사용했습니다. 함께 작성한 커밋에는
`Co-Authored-By: Claude`가 표시되어 있습니다.

## 라이선스

MIT. [LICENSE](LICENSE)를 참고하세요.
