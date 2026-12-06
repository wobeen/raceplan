# Changelog

이 프로젝트의 주요 변경을 적습니다. 형식은 [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/)를 따르고,
버전은 [Semantic Versioning](https://semver.org/lang/ko/)을 따릅니다(0.x 동안은 기능이 바뀔 수 있습니다).
Notable changes, following Keep a Changelog and Semantic Versioning.

## [Unreleased]

## [0.4.0] - 2026-12-06

추종기 선택: 같은 경로를 여러 추종기로 비교. Selectable path trackers.

### Added
- 추종기 6종: `pure_pursuit`(기본, 기존과 같은 결과), `stanley`, `adaptive_pure_pursuit`, `rear_wheel_feedback`, `lqr`,
  `mpc`(조향·가속 동시 결정 제약 MPC, 선택 의존성 `raceplan[mpc]` = OSQP, Windows exe에 포함). MPC를 뺀 추종기는 조향만
  다르고 속도 제어(PID·목표 속도·접근 감속)는 공통 코드 하나를 씁니다. 기본 게인과 고른 방법은 `docs/TRACKERS.md`.
- planner × 추종기 조합 실행: `--trackers`, `--tracker-config FILE.yaml`, `--baseline-tracker`(workflow·experiment·suite·watch·탐색기 새 실행).
  경로는 planner마다 한 번 계획해 추종기끼리 공유합니다. 결과 CSV에 `tracker` 열, 짝비교에 "planner 비교(같은 추종기)"와
  "추종기 비교(같은 planner)"(`paired.csv`의 `pairing`), `analysis.json` 스키마 3.
- 사용자 조향 규칙: `SteeringLaw`를 구현한 파일을 `--custom-tracker FILE.py:CLASS`로(예제 `examples/my_steering.py`).
  `steer()` 예외는 그 에피소드만 `tracker_error`(종류·메시지·코드 위치)로 남기고 탐색기에서 편집기로 이동할 수 있습니다.
- 탐색기: 추종기 선택·기준 추종기·사용자 조향 규칙 파일, 단위(planner · 추종기)별 리더보드·표·재생, 짝비교 전환,
  추종기만 다른 두 실행의 실행 비교("추종기 A → B"), MPC 표시 "(조향+가속)".

### Changed
- `comparison.csv`에 `tracker`, `tracker_error_*` 열이 생겼습니다. 열이 없는 예전 결과는 `pure_pursuit`로 읽습니다.

## [0.3.1] - 2026-12-06

탐색기 가독성 개선. Explorer readability.

### Changed
- 탐색기 가독성: 실행 비교 표를 ① 도달 ② 짝 ③ 지표 변화로 묶은 2단 머리글, 열마다 설명(마우스), 좋아짐·나빠짐 색, 범례 정리.
  리더보드·에피소드 표·Inspector의 지표 이름을 "추종 오차 RMSE", "완료 시간", "최소 여유(clearance)", "계획 시간"처럼 풀어 쓰고
  단위를 괄호로, 보조 글자 대비를 높였습니다. README 사용 화면도 새 화면으로 바꿨습니다.

## [0.3.0] - 2026-12-05

편집기 다음 단계: 플래너 오류 추적, 지도 난이도, 결과 공유, 기능용 벤치마크, 배포 준비. Error locations, map difficulty, sharing, a functional benchmark and packaging.

### Added
- 계획 오류 위치: 사용자 플래너 `plan()` 예외가 난 사용자 코드의 파일·행을 결과 CSV(`planning_error_location`)와 Inspector에
  보이고, 편집기에서 그 행으로 바로 이동.
- 지도 난이도 지표: 열린 case의 차량 기준 병목 폭·차폭 대비·측면 여유·필요 곡률 대비·우회 비율·점유율(`/api/difficulty`).
  쉬움·보통·어려움은 화면 표시용 경험 기준이며 연구 결과가 아닙니다.
- 실행 HTML 내보내기: 열린 실행을 이미지까지 넣은 HTML 한 파일로 내려받기(`리포트 ↓`, `/api/export/report.html`).
- 표준 벤치마크 세트 v1(기능용, 연구 근거 아님): seed 지도 3종 × 4, `python -m raceplan.benchmark`, `docs/BENCHMARK.md`.
- `--window`: 탐색기를 Edge·Chrome 앱 창으로 열기.
- PyPI 배포 준비: 패키지 메타데이터, 수동 Trusted Publishing 워크플로(`release.yml`), CI 패키지 검사, `docs/RELEASING.md`.

### Changed
- case가 12개를 넘는 suite 행렬을 쪽으로 나눠 보입니다.

## [0.2.0] - 2026-12-04

탐색기 안에서 플래너 파일을 고치는 편집기 패널. Explorer editor panel for planner files.

### Added
- 탐색기 편집기 패널: 사용자 플래너 파일을 열어 고치고 저장(CodeMirror 6 번들, MIT), 예제로 새 파일 만들기, 디스크 변경 충돌
  감지, 줄 끝·BOM 유지, watch 연동, 실패한 실행의 오류 행으로 이동. exe에는 CodeMirror 고지(`licenses/CodeMirror/`)가 들어갑니다.
- 오픈소스 정리: CHANGELOG, CONTRIBUTING, SECURITY, 이슈·PR 템플릿, README 배지와 다운로드 안내.

### Changed
- 내부 작업 기록(HANDOFF, STEERING)을 `docs/dev/`로 옮겼습니다.
- 보안 지원 버전을 0.2.x로 옮겼습니다(SECURITY.md).

## [0.1.0] - 2026-12-03

첫 공개 릴리스. First public release.

### Added
- 같은 지도·차량(자전거 모델)·추종기(Pure Pursuit·PID)·충돌 판정·잡음으로 Dijkstra, A*, Hybrid A*와 사용자 플래너를
  비교하는 시뮬레이터. 요약·경로·궤적 CSV, 설정·소스 해시 manifest, 분석, PNG (`raceplan-workflow`, `raceplan-analyze`).
- 여러 시나리오 일괄 실행과 HTML 리포트 (`raceplan-suite`, `raceplan-report`).
- 저장 결과 탐색기: 비교 분석, 나란히 재생, 실행 연결, 플래너 파일 watch, suite 전체 보기, 실행 간 비교
  (`raceplan-gui`, `raceplan-watch`).
- seed 지도 생성기: 흩어진 섬·엇갈린 벽과 창·좁은 통로 지도를 seed 범위로 바이트까지 재현 가능하게 생성
  (`raceplan-generate`, [docs/SEED_MAPS.md](docs/SEED_MAPS.md)).
- Windows x64 배포판 `RacePlan.exe`(Python 불필요, [docs/WINDOWS_EXE.md](docs/WINDOWS_EXE.md)).
- GitHub Actions CI: Windows(Python 3.13)·Ubuntu(3.11·3.13) 전체 테스트와 exe 빌드(번들 소스와 checkout의 바이트 동일성 검사).
- 연구 기록: 사전 등록 → 독립 검토 → 1회 실행 절차(정책 v2)와 그 결과. 최종 주장 범위는
  [docs/LITERATURE_GAP.md](docs/LITERATURE_GAP.md) 8.3.

### Fixed (릴리스 전 수정)
- Windows에서 탐색기·watch가 시작한 실행이 끝난 뒤 플래너가 띄운 자식 프로세스가 남을 수 있던 문제. venv의 `python.exe`(launcher)가
  job object 할당 전에 실제 인터프리터를 띄우는 경쟁이었고, 워커를 일시 정지 상태로 만든 뒤 할당하고 재개하도록 고쳤습니다.

[Unreleased]: https://github.com/wobeen/raceplan/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/wobeen/raceplan/compare/v0.3.1...v0.4.0
[0.3.1]: https://github.com/wobeen/raceplan/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/wobeen/raceplan/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/wobeen/raceplan/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/wobeen/raceplan/releases/tag/v0.1.0
