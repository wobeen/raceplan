# GUI 계획: RacePlan Explorer

브랜치 `feature/gui-explorer`(1단계), `feature/gui-compare`(2단계). 상태: **1단계(결과 탐색)와 2단계(비교 분석) 완료** — 비교 탭의
Paired Δ·산점도·나란히 재생, 화면 상태 URL 저장·복원, 에피소드·coverage CSV 내보내기, 겹친 점 seed 선택과 표↔차트 선택 연동.
목업은 `docs/gui/mockup.html`(샘플 데이터, 브라우저에서 열기). 목업의 차트 옵션·터미널·코드 패널·
실험 셋 생성·타일 재배치는 뒤 단계 기능이며 실제 앱에는 아직 없다.

1단계에서 목업과 달라진 점: 실험 셋 목록 대신 저장된 실행 목록을 보여 주고, Paired Δ 자리에는
정렬·필터 가능한 에피소드 표를 둔다. 계획시간은 `paired.csv`에 차이 값이 없어 값만 표시한다.
데스크톱 창(`--window`)은 exe와 함께 4단계로 미뤘고, 지금은 브라우저로 연다.

## 목적

비교 실험 수치를 글·정적 PNG로만 보면 분석·활용이 어렵다. 저장된 실험 결과를
직접 걸러 보고, 궤적을 재생하고, planner를 paired로 비교하는 도구를 핵심 기능으로 둔다.
MVP 장난감이 아니라 `raceplan-report`와 같은 층위의 정식 기능이다.

## 원칙

- GUI는 결과를 **읽고 보여주는** 층이다. 계획·주행 로직은 건드리지 않고, 실행은
  기존 `raceplan.workflow`/`suite`를 호출한다(③단계).
- 저장 결과를 재계획·재주행하지 않는다(`report`와 동일). provenance/hash 검증을 재사용한다.
- 집계 분모·coverage·실패(planning_error, 충돌, timeout)를 숨기지 않는다.
- 기존 CLI·CSV 스키마·봉인 산출물은 변경하지 않는다. GUI는 additive.

## 구조

- 백엔드: Python 표준 `http.server` 기반 로컬 서버(127.0.0.1 전용). 신규 의존성 최소화.
  `episodes/paired/planning/coverage.csv`, `provenance.json`, 저장 궤적을 JSON API로 제공.
- 프론트엔드: 정적 HTML/JS(번들러 없음), SVG 렌더링. 기존 HTML 리포트 코드 재사용 검토.
- 진입점: `raceplan-gui [RESULT_DIR]`(브라우저 열기), `--window`(pywebview 데스크톱 창).
- 패키징: optional extra `gui`(pywebview). exe는 PyInstaller로 4단계에서 시도.

## 단계 (각 단계 완료·검증마다 커밋)

1. **결과 탐색** — 폴더 열기, case/planner/결과/seed 필터·정렬, KPI 카드, 행 선택 시
   지도 위 계획 경로+실제 궤적, 시간 슬라이더 재생, 충돌 지점 표시.
2. **비교 분석** — paired Δ 지표 strip plot(제외 쌍 수 표기), 지표 산점도, 두 planner
   같은 시간축 나란히 재생, 차트 점→표 행 연동, 필터 상태 URL 저장·CSV 내보내기.
3. **실행 연결** — 사용자 플래너 선택, 비교 실행, 로그/진행, 파일 변경 감지 시 자동
   재실행(watch), 새 결과 자동 갱신. CLI는 `raceplan-watch FILE.py:CLASS` 병행.
   사용자 코드는 별도 프로세스·timeout으로 격리, 임의 코드 실행 경고를 UI에 표시.
4. **exe 배포** — PyInstaller 단일 폴더/exe, 설치 검증 문서.

## 열린 질문

- 저장 궤적(확인 완료): case별 `comparison_trajectory.csv`에 step별 시각·위치·yaw·속도·가속도·조향·
  추적오차가, `analysis/clearance_samples.csv`에 step별 footprint clearance가 있다. 재생과 시계열에
  충분하다. 단 `results/raw/`는 Git 제외라 로컬에만 있다.
- 옆 패널의 터미널·코드 편집기(사용자 요청, 3단계): 목업은 동작 모양만 보여 준다. 실제 구현은 터미널에
  PTY 연결(Windows는 ConPTY)과 xterm.js 계열, 편집기에 CodeMirror 또는 Monaco가 필요하다. 로컬 서버가
  셸을 열게 되므로 127.0.0.1 바인딩과 세션 토큰을 필수로 두고, 라이브러리는 번들 포함 여부를 함께 검토한다.
- 다국어: 한국어 우선, 영어 문구는 이후.

## 검증 방침

기존 규칙대로 구현을 마친 뒤 테스트를 묶어 실행한다. 서버 API는 저장 결과 fixture로
pytest, 화면은 스크린샷 시각 확인. 결과 수치는 `report`/`analyze` 출력과 일치해야 한다.

## 목업 v5 결정 사항 (사용자 피드백 반영)

- 화면: 16:9 고정, 스크롤 없음. VS Code 복제가 아닌 RacePlan 고유 구성
  (실험 셋 · Starting grid · 리더보드 · 트랙 · 텔레메트리 타임라인 · Inspector).
- 리더보드 체크박스: 체크한 알고리즘의 경로만 트랙·타임라인에 표시.
- 지도: 파일(maps/*.yaml)로 불러온 목록에서 선택(썸네일·크기 표시, 파일/폴더 추가).
- 실험 셋: 지도·planner·seed 묶음을 여러 개 만들어 두고 전환. "새 셋" 대화상자로 생성.
  사용자 확정: 셋은 YAML 파일로 저장한다(기존 `examples/suite.yaml` 형식 기준). CLI와 GUI가 같은 파일을 쓴다.
- Paired Δ와 계획시간×RMSE 차트는 선택 옵션(패널 메뉴). 계획시간×RMSE는 기본 숨김.
- 타일은 제목줄을 끌어 자리 교체, ✕로 숨김. 크기 조절은 미정.
- 옆 패널: 상단 버튼으로 터미널(여러 개)과 코드 편집기를 탭으로 열고, 폭을 조절한다.
- Inspector: 지표와 A* 대비 차이, 실패 요약(실패 시에만), 타임라인과 연동되는 시계열(추적오차·clearance·
  속도·조향)을 보여 준다. 차이는 `paired.csv` 규칙을 따른다: RMSE·시간은 둘 다 도달, clearance는 둘 다 주행.
- 스타일: 흰색 기반 리퀴드 글라스(반투명 패널, 배경 블러, 상단 하이라이트, 알약형 컨트롤). 체크박스는 글자 크기에 비례하는 큰 크기.
- 구현 시 주의: 창 비율이 16:9보다 넓으면 폭 기준 배치는 세로 스크롤이 생긴다. 실제 앱은 창 높이까지 고려해 16:9 영역을 맞춘다.
- 타임라인: 화면 높이의 약 17%로 축소. planner 4개가 한계에 가까우므로 5개 이상이면 레인 스크롤이나 접기가 필요하다.

## 2단계 진행 기록 (브랜치 feature/gui-compare)

완료: 상단 `탐색 | 비교` 탭, Paired Δ strip plot(지표 RMSE·완료시간·clearance), 산점도(X 계획시간 로그, Y RMSE),
planner·seed·결과 필터, 점 선택 → Inspector 연동. 집계는 서버(`raceplan/gui/analysis.py`)에서 저장 결과로만 계산하고
`/api/compare/delta`, `/api/compare/scatter`로 제공한다. 필터 값은 키를 반복해 보낸다(`planners=a&planners=b`,
빈 값은 "아무것도 선택 안 함"). 분모(후보 쌍/기록)와 제외 사유(짝 없음·결과 필터·조건 미충족·Δ 없음)는 화면에 항상 표시한다.

설계 대비 변경: 초안은 "새 엔드포인트 없음, 브라우저 집계"였으나 분모·제외 사유를 pytest로 검증하려고 서버 집계로 바꿨다.
`report._load`가 저장 기준 planner를 case에 `baseline`으로 추가한다(additive).

나란히 재생(완료): 비교 탭 세 번째 패널. A/B planner와 상단 seed를 고르면 두 지도(같은 `viewBox`, 같은 CSS 크기)를
한 시계로 재생한다. 시간축은 0초부터 **두 기록 중 늦은 마지막 표본**까지이고, 속도 0.5–4×, 슬라이더(키보드 포함)를 쓴다.
상태 전이는 서버 `analysis.replay()`가 저장 표본에서 계산해 `/api/compare/replay?run&case&a&b&seed`로 준다:
`waiting`(첫 표본 전, 차량 없음) → `driving` → `ended`(마지막 위치·결과·시각 고정, 충돌은 링) 또는 `no_record`
(사유 `missing_episode`/`no_samples`/`invalid_samples`). 첫 표본 전·마지막 표본 뒤의 움직임은 만들지 않으며,
"저장 에피소드 n/2 · 재생 가능 n/2" 분모를 항상 표시한다. 재생 패널에 들어갈 때 현재 선택 planner가 B가 되고(A는 저장 기준),
A/B 머리줄을 누르면 Inspector 대상이 바뀐다. 설계안의 "차트별 별도 재생 버튼"은 이 규칙으로 대체했다.
표본 유효성은 `analysis.trace_valid()` 한 곳에서 정하고 `/api/case` trace에 `valid`로 함께 준다(additive). 무효 궤적은 재생·시계열에
쓰지 않고 "궤적 데이터 오류"로 표시한다. 에피소드 행 누락처럼 저장 결과 무결성이 깨진 경우는 기존 계약대로 run 전체가 422이며,
`missing_episode`/`no_samples`는 무결성을 통과한 결과의 슬롯별 사유다(실제로는 계획 실패가 `no_samples`).

URL 저장·복원(완료): 화면 상태를 주소에 담아 새로고침·링크 공유·뒤로/앞으로로 복원한다. 키는 `run`, `case`, `seed`, `planner`(Inspector),
`view=cmp`, `panel=scatter|replay`, `filter=fail|ok`(표), `sort`·`dir=desc`, `metric`, `x=runner`, `out=reached|fail`(비교 결과), 목록
`track`·`planners`·`seeds`(비교 API처럼 키 반복, 키 없음 = 전체, 빈 값 = 선택 없음), 재생 `a`·`b`·`speed`, 시각 `t`(탐색은 기본값이 끝,
재생은 0). 기본값은 생략한다. 시각 `t`만 바뀌면 `replaceState`(슬라이더·재생 정지 뒤 0.3초에 한 번), 다른 조작은 `pushState` 한 번이다.
첫 진입과 뒤로/앞으로는 같은 복원 경로(`restore`)로 기본값에서 시작해 값을 검증하며, 복원 중에는 주소를 쓰지 않는다.
맞지 않는 값은 기본값으로 대체하고(없는 run·case는 다른 결과로 대체하지 않음) 상단 "링크 설정 N개를 적용하지 못했습니다" 알약과
상세 목록으로 알린다. 기존 `?run=` 링크는 그대로 동작한다. 설계안의 "결과 코드 목록" 대신 표·비교 결과 필터는 화면 선택지 그대로 저장한다.

CSV 내보내기(완료): 서버가 저장 파일에서 만든다(`GET /api/export/episodes.csv?run&case&filter=all|fail|ok`,
`GET /api/export/coverage.csv?run`). 에피소드는 저장 `analysis/episodes.csv`의 헤더·셀 문자열·행 순서 그대로이며, 탐색 표 필터와 같은
조건으로 일치하는 행 전부를 담는다(화면 정렬과 무관, 빈 레코드는 report처럼 건너뜀). 로드 때 case별로 파일 경로와 sha256을 고정하고,
경로가 다른 곳을 가리키거나 바이트가 바뀌면 422다. coverage는 내보낼 때마다 `_load`로 다시 검증해(report와 같은 경로) run의 모든 case
(미완료 포함)를 suite `coverage.csv` 열 이름(`case_id, status, expected_episode_count, raw_episode_count, included_episode_count,
missing_episode_count, failed_phase, error_type, error_message`)으로, 값은 report의 Case coverage 표와 같게 쓴다. 모르는 수는 빈 칸이다.
필수 키(`run`, 에피소드는 `case`)가 없거나 비었거나 반복되면 400이고, coverage에 `case`·`filter`를 주면 400이다.
UTF-8 BOM + CRLF, 파일명은 `filename*`(UTF-8). 공백·제어문자·BOM 뒤에 `=, +, -, @`로 시작하는 값(십진·지수 숫자 제외, 헤더 포함)이 있으면
값은 원본 그대로 두고 `X-RacePlan-CSV-Formula-Risk: 1`을 보내 화면이 저장 전에 확인받는다. 버튼은 에피소드 카드 제목줄과 coverage 알약 안에
있고 run·case 전환 중에는 꺼진다. 내려받기는 주소·history를 바꾸지 않는다.

겹친 점 seed 선택·표↔차트 연동(완료): 산점도는 원본 (x, y)가 정확히 같은 점을 planner와 무관하게, Paired Δ는 같은 레인의 정확히 같은
Δ를 한 표식(×N)으로 묶는다(반올림으로 묶지 않고, 다른 값은 지터로 벌림. 결과가 섞인 Δ 묶음은 마름모). 묶음을 클릭·Enter·Space하면
seed 선택 목록이 열리고(↑↓·Enter·Esc·닫기), 확정만 선택을 바꾸어 history 1개를 남긴다. 비교 데이터를 다시 받는 동안에는 이전 점을 고를 수 없다.
차트 아래 상태줄이 선택(planner·seed)의 점 표시 여부와 사유를 보여 준다. 사유는 서버가 additive 필드로 준다:
`scatter.excluded`, `paired_delta.excluded_pairs`(planner·seed·reason, planner/seed/결과 필터 제외 포함, 기존 카운트와 같은 사유).
탐색 표 위에는 "표시 n / 전체 m행"과, 선택이 표 필터에 숨으면 "선택 행 숨김" + [전체 보기로 전환]을 보이며 숨긴 행을 끼워 넣지 않는다(CSV 범위와 같음).
표는 선택·필터·run·case가 바뀔 때만 선택 행으로 스크롤한다. 새 URL 키는 없다. 설계안의 Inspector 상태줄·버튼은 공간 때문에 넣지 않았다.
목록은 Tab으로 벗어나거나 run·case 전환·재요청·복원 때 닫히고, 로딩 중에는 열기·확정을 막는다. 요약을 먼저 배치한 뒤 차트 영역을 잰다.

## 3단계 진행 기록 (브랜치 feature/gui-run)

3-1 실행 연결(완료): "저장된 실행" 카드의 `+ 새 실행` 대화상자에서 시나리오(서버가 `--scenarios` 폴더에서 찾은 시나리오 YAML),
내장 planner(1개 이상), 사용자 플래너 `FILE.py:CLASS`(줄마다 하나, 상대 경로는 서버를 시작한 폴더 기준, 네트워크 공유 경로 불가), seed, 기준을 골라
실행한다. 사용자 플래너가 있으면 "이 파일의 코드가 이 컴퓨터에서 실행됨" 경고와 신뢰 확인이 필요하고, API도 `trust_user_code: true`를 요구한다.
실행은 GUI 서버가 아니라 `python -P -m raceplan.gui.workflow_runner` 별도 프로세스다. 이 모듈은 `raceplan.workflow.main`을 그대로 부르되
Windows에서 서버가 workflow.json을 읽는 순간 상태 저장(`os.replace`)이 막히면 잠깐 재시도한다(workflow.py는 출처 해시 대상이라 바꾸지 않음).
`-P`는 서버 작업 폴더의 같은 이름 모듈이 import되는 것을 막는다. 한 번에 하나, 시간 제한(`--run-timeout`, 기본 900 s)과 취소가 있고,
멈출 때는 프로세스 트리 전체를 끈다(Windows `taskkill /T`, POSIX 프로세스 그룹). 결과는 `<root>/gui-runs/<시각>-<시나리오>`에 저장되어
기존 탐색·비교 화면으로 열린다. 진행은 workflow.json phase, 로그는 stdout·stderr 끝 400줄(한 줄 2000자, 한 번 읽기 64 KiB 제한).
완료되면 목록을 다시 읽고 새 run을 연다. 시간 초과·취소·서버 종료(SIGTERM·SIGHUP·SIGBREAK 포함)로 멈춘 실행은 서버가 그 폴더의
workflow.json을 workflow 자체의 중단 기록과 같은 형식(status failed, error Timeout/Cancelled)으로 남긴 뒤 종료해, 목록·coverage에 실패로 보인다.
보안: 읽기는 그대로 GET. 실행·취소는 POST만 받으며 Host 검사, Origin이 정확히 이 서버, 세션 토큰(`X-RacePlan-Token`), `application/json`,
본문 16 KiB 이하가 모두 맞아야 한다. 토큰은 페이지·API 응답에 없고 `raceplan-gui`가 열거나 출력하는 주소의 `#token=…`(서버로 전송되지 않는
조각)으로만 전달된다. 페이지는 그것을 이 출처의 localStorage에 두고 주소에서 지운다. 그래서 페이지만 받아 가는 다른 로컬 프로그램·계정은
실행을 시작할 수 없고, 토큰 없이 연 탭은 읽기 전용이다. 시나리오·planner는 서버가 제시한 목록만 받는다. 실행 기능은 `--scenarios` 폴더가
있을 때 켜지고 `--no-run`으로 끈다. GPT 사용 한도 때문에 설계는 Claude, 독립 검증은 Claude 보안·정확성 리뷰어 에이전트가 맡았다(Astra는 한도 해제 후).

3-2 watch(완료): 실행 대화상자에서 사용자 플래너를 고르고 "저장할 때마다 자동으로 다시 실행"을 켜면 서버가 그 파일들을 1초마다 확인한다
(크기·시각·inode가 바뀔 때만 sha256). **같은 새 내용이 두 번 연속 보일 때만** 변경으로 쳐서 쓰다 만 저장·에디터의 파일 교체 중 사라짐·되돌린
저장은 실행하지 않는다. 변경되면 실행 중인 watch 실행을 취소해 workflow.json에 "stopped by watch: the planner file changed"로 남기고 새 실행을
시작한다. 16 MiB 초과 파일, POSIX에서 다른 사용자 소유가 된 파일은 실행하지 않고 이유를 watch 줄에 보인다. watch는 하나뿐이고 watch 중에는
단일 실행이 409, "watch 끄기" 뒤에는 새 실행이 시작되지 않는다. watch 스레드가 예기치 않게 죽으면 꺼짐과 원인을 보인다.
API: POST `/api/watch`(실행 요청과 같은 본문·검사), POST `/api/watch/stop`, GET `/api/runs-version`(run id + 상태 파일 mtime 서명),
run-options에 `watch` 상태, 작업에 `trigger`(start/change)·`watch_run`. 페이지는 run-options를 1.5초마다 읽어 서버의 현재 작업을 따라가고,
완료되면 대화상자를 연 채로 새 결과를 연다. 목록은 3초마다 서명만 확인해 바뀌면 다시 읽고 새 run에 "새" 표시(열면 사라짐). 다른 창의
CLI가 만든 결과도 나타난다. CLI `raceplan-watch FILE.py:CLASS... --scenario X.yaml [--planners] [--seeds] [--baseline] [--output-root results/raw]
[--interval ≥0.2] [--timeout] [--once]`는 같은 Jobs를 쓰고(명령줄에 파일을 적는 것이 신뢰 확인), 실행마다 planner별 도달 수 또는 실패 이유와
로그 끝을 출력한다. `--once`는 완료면 0, 실패 1, 중단 130. 결과 폴더 이름에 무작위 4자리를 붙여 탐색기와 CLI가 같은 초에 만들어도 겹치지 않는다.
저장마다 폴더가 쌓이며 자동 정리는 하지 않는다(대화상자 안내).

## 4단계 진행 기록 (브랜치 feature/gui-exe)

exe 배포(완료, 사용 안내·검증표는 `docs/WINDOWS_EXE.md`): PyInstaller onedir로 `RacePlan.exe` 하나를 만든다(인자 없음·`gui` =
탐색기, `watch` = raceplan-watch, 숨은 `--workflow-worker` = 비교 실행 프로세스). 배포는 `RacePlan-<버전>-windows-x64.zip`
(+sha256), 빌드는 `packaging/windows/build.py`(CPython 3.13 x64만, `exe` extra의 PyInstaller 6.22.3). RacePlan 모듈은 원본
`.py`로 넣어(`module_collection_mode py`) provenance의 소스 해시가 개발 설치와 같고, 빌드가 바이트 동일성을 검사한다.
exe에서 기본 시나리오는 exe 옆 `scenarios/`, 결과는 `%LOCALAPPDATA%\RacePlan\results\raw`(쓰기 불가·OneDrive 동기화 폴더 회피),
명시 경로는 그대로. 런타임 옵션 `X utf8`·`u`(frozen은 PYTHON* 환경 변수를 무시).
모든 실행(개발 설치 포함)은 Windows에서 KILL_ON_JOB_CLOSE Job Object에 넣은 뒤 stdin 시작 신호로 플래너를 로드한다:
취소·시간 초과·종료와 정상 종료 뒤에 남은 손자 프로세스까지 멈추고, 부모가 사라지면 아무것도 로드하지 않는다(3단계의
"손자 프로세스 잔류" 한계 해소). 콘솔 창 닫기(CTRL_CLOSE_EVENT)는 4초 마감 안에 워커를 먼저 멈추고 Cancelled를 기록한다.
누락 모듈은 실패한 실행의 마지막 import 오류로 안내하고, Inspector에 "Python 설치판용 명령" 표시. `--window`(pywebview)는 하지 않았다.
설계 GPT sol, 검증 GPT sol(P1 없음, P2 5·P3 5 반영). 남은 결정이던 RacePlan `LICENSE`는 2026-12-03 MIT로 추가했다.

## 보완 2-1: suite 전체 보기 (브랜치 feature/gui-suite-all)

실사용 점검(sharp_turn 플래너, holdout 4 case)에서 suite 합계를 GUI에서 볼 수 없던 문제를 고쳤다. suite를 목록·자동 선택·CLI로
열면 "전체 N case"로 열린다(주소 `scope=all`, `case`와 함께 쓸 수 없음. 예전 `?run=` 링크는 예전처럼 첫 case).
- 리더보드 = 포함 case 합계, 트랙 자리 = planner × case 도달 행렬, 표 = case 열 포함 전체 에피소드, 타임라인·재생은 case를 고른 뒤.
  행렬 칸·표 행·비교 점을 누르면 그 case로 들어간다(history 1회, 비교 planner·seed 필터 유지, 뒤로 = 전체).
- 합계 정의는 `suite.py`의 `_summaries`와 같다(충돌 = 'True', 계획 실패 = success 아님, 성공 중앙값 = 포함 case의 도달 행 전체에서,
  미완료 슬롯을 합성하지 않음). `suite.py`는 연구 결과 출처 해시 대상이라 수정·공유하지 않고 `gui/suite_view.py`에 두었으며,
  suite가 집계를 쓴 뒤(phase complete)에는 저장된 `summary.csv`·`case_summary.csv`와 값·행·열을 대조해 Inspector에 일치/불일치를
  표시한다. 도달 행의 RMSE·완료시간이 비유한·빈 값이면 위치를 밝힌 오류(422)로, 빼거나 0으로 바꾸지 않는다.
- 한 응답 = 한 로드 스냅샷: `/api/suite/overview`가 합계·행렬·행과 같은 시점의 run(case 목록·coverage)을 함께 준다.
- 비교(Paired Δ·산점도)는 case마다 단일 case 규칙으로 계산한 뒤 모은다(다른 case끼리 짝짓지 않음, 기준이 다르면 레인 분리,
  기준 없는 case 표시). 요약에 필터로 뺀 쌍·기록 수를 따로 적는다.
- 내보내기 `/api/export/suite-episodes.csv`: 첫 열 `case_id`, case 순서·저장 순서·저장 셀 그대로, 헤더가 다르거나 파일이 바뀌면 전체 실패.
- 함께: 새 실행 폴더 이름 = 시나리오 이름(없거나 파일 이름과 같으면 폴더-파일), 지도 표시 `상위폴더/이름`, 빈 목록 안내를 목록 카드 안으로.
설계 GPT sol(채택, 집계 공유만 위처럼 변경). 검증 GPT sol 1차 FAIL(P1: 두 번 로드해 한 화면에 다른 시점이 섞일 수 있음, P2 5·P3 3) →
반영 후 재검증 FAIL(로드 중 suite.json 재기록 경합, DictReader가 손상 CSV를 메움, 집계 실패본 미표시, 전환 중 이전 비교 조작, 신규 P2 2) → 반영:
로드한 suite.json 해시가 검증된 것과 다르면 다시 로드, 저장 집계는 열 이름 반복·행 너비·따옴표 손상을 거절(strict), 비교 응답에 같은 시점의
case id: 화면의 case 목록보다 새로우면 전체 보기를 다시 읽는다(필터 유지, 좁힌 필터에 새 planner·seed는 꺼진 채 추가, 같은 목록으로는
한 번만 시도하고 실패하면 알림). 전환 중 비교 조작은 inert로 막는다. 3차 확인: 지적 4건 해결, 남은 P2 2건(재시도 반복, 필터 확장)도 반영.
유지: 양쪽 도달 쌍의 수치 손상은 `report.py`의 쌍 검증이 case 없이 거절한다(출처 해시 대상이라 고치지 않음, 단일 case와 같은 동작).
보류: 큰 suite 행렬의 페이지 나눔(카드 안 스크롤로 전부 볼 수 있음), 미완료 열의 Inspector 상세(배너로 상태·오류 표시).

## 보완 2-2: 연구 조건 실행 (브랜치 feature/gui-suite-all)

실사용 점검에서 GUI 새 실행·watch가 시나리오 1개·노이즈 0만 되어 연구 결과와 다르게 나오던 문제를 고쳤다.
- 새 실행 대화상자(두 열, 1280×720 한 화면): 시나리오 여러 개 체크(최대 16, 8개 넘으면 거르기), seed(모든 시나리오에 같은 seed),
  노이즈 5필드(`NoiseConfig`, "연구 값" = `results/turn_aware_holdout.py`의 4종), 실행량 미리보기(시나리오×seed×planner,
  한도: 시나리오×seed ≤ 200, 에피소드 ≤ 1000), 노이즈가 모두 0이고 seed가 여러 개면 "seed마다 결과가 같다" 안내.
- 시나리오 1개·노이즈 0은 예전처럼 workflow, 그 밖에는 suite로 실행한다(`raceplan-suite`와 같은 형식·출력, 결과는 2-1 전체 보기로).
  서버가 suite 설정을 `gui-runs/.suite-inputs/<실행 이름>.yaml`에 절대 경로로 쓰고 `suite.load_config`로 미리 검사(사용자 코드 실행 없음)한
  뒤, 같은 워커(`workflow_runner --suite`, exe는 `--workflow-worker --suite`)가 시작 신호 뒤 `suite.main`을 부른다. 시작 신호·Job Object·
  시간 제한(실행 전체에 한 번)·취소는 단일 실행과 같다. 멈추면 `suite.json`을 interrupted로(진행 중 case는 failed, 그 case의
  workflow.json도 failed, 시작 못 한 case는 not_run, coverage 재계산, 합계 CSV는 만들지 않음). case id = 시나리오 경로 슬러그
  (suite 규칙: 안전 문자, 대소문자 무시 중복·Windows 예약어 회피). 실행 폴더 이름 = 첫 시나리오 이름 + `-plusN`.
- 작업 창: case 진행(i/N, 완료·실패·미실행 수, 실패 case와 이유), 일부 case가 끝난 suite는 "끝난 case 열기".
- 사용자 플래너 클래스 고르기: 파일 경로 → `POST /api/planner-classes`가 `ast`로 최상위 클래스 중 `Planner`(또는 내장 planner 클래스)를
  import 별칭·모듈 이름·같은 파일의 다른 planner 클래스를 거쳐 상속한 것을 찾는다(파일을 import·실행하지 않음, 1 MiB 이하, 로컬 파일만).
  다른 모듈을 거친 상속·이름 재정의는 추측하지 않고 "그 밖의 클래스"로 보여 준다. 체크 = 아래 `FILE.py:CLASS` 목록 한 줄(직접 입력 유지).
- watch CLI: `--scenario` 반복, 노이즈 옵션(`--steering-std-rad` 등). 준 파일만 허용(공통 상위 폴더를 뒤지지 않음), seed 생략은
  시나리오 seed가 모두 같을 때만. suite 결과는 완료 case 합계와 실패 case를 출력한다.
실측: GUI로 holdout 4 case × seed 11 12 13 × 5 planner(연구 노이즈) 3 s → 전체 보기, 저장 집계 일치. 같은 입력의 CLI `raceplan-suite`와
summary.csv·case_summary.csv 수치 동일(시간 열 제외). 실사용 점검 때의 CLI 결과(sharp_turn_astar 0/12)와 다른 것은 플래너 파일이 그 뒤
수정됐기 때문(provenance 해시 b5fa925… → f45bde0…) — 2-3(실행 간 비교)이 다룰 상황.
설계 GPT sol(채택; 변경: 생성 설정만 `.suite-inputs`에 두고 실행 폴더 구조는 그대로, 플래너 폴더 탐색 API 없음, 부모 강제 종료 후 복구는
기존 단일 실행처럼 미구현).
검증 GPT sol 1차 FAIL — P1: suite의 사전 해시 직후 플래너 파일이 저장되면 case는 새 버전을 실행하는데 suite 기록은 이전 버전(suite.py가
잡지 않음, suite.py는 수정 불가) → `suite_view.planner_versions`(provenance input_sha256 ↔ case manifest의 실제 로드 sha)로 작업 결과·
전체 보기 Inspector·CLI에 경고(수치는 숨기거나 고치지 않음; watch는 저장 시 실행을 취소·재실행). P2 반영: 첫 저장 전 중단도 interrupted로
기록(전 case not_run, 예상 분모), 저장 상태가 complete면 작업도 complete, 사전 검사는 잠금 밖, CLI 합계는 suite.json의 complete case만,
매 실행 시나리오 경로(폴더 안·별칭 중복) 재검사, 스캔은 정의 순서대로(전방 참조 불인정·재바인딩·마지막 정의)·제한 읽기·해석 후 UNC 거부,
partial 자동 열기·늦은 완료가 새 결과를 덮지 않음, 단일 실행 응답의 `scenario` 유지. 유지: 집계 중 중단 때 남는 부분 CSV(suite.py 동작;
전체 보기는 phase complete 전에는 대조하지 않고 "합계 없이 끝남"으로 표시). 보류: CLI에서 서로 다른 드라이브의 시나리오(오류로 안내).

## 보완 2-3: 실행 간 비교 (브랜치 feature/gui-suite-all)

실사용 점검에서 watch로 가중치를 바꾼 실행들이 시각으로만 구분되고 이전 실행과 비교할 수 없던 문제를 고쳤다.
- 실행 목록: 사용자 플래너 파일 sha256 앞 8자리(서로 다른 파일 내용이 여럿이면 `+N`), 한 planner가 case마다 다른 (파일, 클래스)면
  "버전 혼합", watch 회차(`watch #N`). 근거는 case manifest의 `custom_planner_sources`(실제로 불러온 바이트)다.
- watch 회차는 엔진 출력 밖 `gui-runs/.run-meta/<실행>.json`에 작업이 끝날 때 원자적으로 기록한다(세션 id, 회차, 계기, 실행 상태
  파일 sha256). gui-runs 아래에서만 읽고, 형식·실행 이름·현재 상태 파일 해시가 맞을 때만 보인다(아니면 "기록 없음", 시각으로 추정 안 함).
- 탭 "실행 비교": B = 지금 연 실행, A = 고른 실행(비우면 같은 조건의 직전 실행). `GET /api/compare/runs?b=&a=`(다른 키·a=b 400,
  없는 실행 404, 저장 기록 손상 422). 한 요청에서 A·B를 각각 한 번 불러 머리말·합계·상세를 그 응답에서만 그린다.
- 짝짓기(`gui/run_compare.py`): case는 저장된 시나리오·지도 파일 sha256이 같을 때만 같은 case(id·경로는 표시만; 같은 id의 입력 변경은
  진단). 실험 정의 버전·노이즈·차량·추종기·시뮬레이션·팽창·충돌 격자·내장 planner 설정이 다르면 그 case는 짝짓지 않는다.
  manifest에 이 근거가 없으면 "기록 부족"으로 뺀다. 같은 planner 이름·공통 seed만 짝, Δ = B − A는 둘 다 도달한 쌍만(지표별 n).
  분모를 섞지 않는다: 각 실행 전체 도달/기록, 짝 수(둘 다·A만·B만·둘 다 실패), 변화 = 짝 안의 (B만 − A만), 짝이 없으면 —.
  엔진 소스(gui/ 제외)·Python·NumPy가 다르면 "플래너만 바뀐 것이 아님" 경고.
- 직전 실행: 양쪽 모두 완료·모든 case 근거 있음·버전 혼합 없음·완료 시각(ISO UTC) 있음, case·조건·seed·planner·엔진·런타임 지문이
  같은 실행 중 B보다 먼저 끝난 마지막 실행. 불러온 뒤 지문을 다시 확인하고, 없으면 이유를 보이고 A를 비워 둔다.
- 실행 비교 탭에서는 watch 완료가 B를 바꾸지 않는다(목록에 "새"로 나타남).
실측: 실사용 점검의 두 suite(b5fa925e → f45bde0d)에서 sharp_turn_astar 0/12 → 3/12, 짝 12 중 B만 도달 3(offset_islands_q1 seed 11–13
충돌 → 도달), 둘 다 도달 0이라 Δ는 —(0), 나머지 planner 변화 0. 1280×720 스크롤 없음.
설계 GPT sol(채택; 축소: 비교 전용 로더·rev/409 대신 기존 검증 로더 재사용 — 지도·궤적 파일이 없는 보관 실행은 비교 불가, 페이지
나눔 대신 카드 안 스크롤). 검증 GPT sol 1차 FAIL(P1: 해시·조건이 빠진 manifest끼리 짝지음, 목록이 실행 폴더 밖 manifest를 읽을 수
있음; P2: 분모 다른 변화 표시, 자동 A 선정 조건, 화면 전환·늦은 응답, sidecar 신뢰, 범위 판정) → 반영. 재검증 FAIL(근거 필드 일부
누락 허용, 상태 파일이 링크일 때 경계, manifest의 중복 seed 이중 집계, 같은 입력을 반복한 suite의 자동 추천, A 선택기 갱신) → 반영:
근거에 노이즈 모델·충돌 격자·엔진 소스·Python·NumPy와 seed 중복 없음 포함, 같은 입력을 반복한 실행은 지문 없음(자동 A 아님), 짝 한쪽
누락이 있으면 full이 아님, 상태 파일·watch 기록은 실행 폴더 안에서만, 전환 중 비교 화면 잠금. 187 passed.
한계: 목록 meta는 상태 파일(시각·크기)·watch 기록이 바뀔 때만 다시 읽는다(봉인된 결과의 manifest가 따로 바뀌는 경우는 다시 열어야 반영).

## 보완 3: 편집기 패널 (main, 2026-12-04)

사용자 결정: 편집기는 CodeMirror 6 번들(MIT), 예제로 새 파일 만들기 포함(있는 파일은 거부).
- 번들: `packaging/editor/`(package.json 정확한 버전 고정, package-lock, esbuild IIFE)가 `static/vendor/codemirror.js`
  (약 408 KiB, 같은 입력이면 같은 바이트)와 `codemirror.LICENSES.txt`(16 패키지 전부 MIT), `codemirror.manifest.json`(sha256·버전·
  라이선스)을 만든다. 다시 만들기: `cd packaging/editor; npm ci; node build.mjs`. `.gitattributes`로 vendor 바이트 고정(`-text`).
  페이지는 패널을 처음 열 때만 스크립트를 읽는다. exe 빌드는 고지를 `licenses/CodeMirror/LICENSES.txt`로 넣는다.
- API(`gui/planner_files.py`, 모두 POST·토큰·Origin, 실행 기능이 꺼지면 403): `/api/planner-file`(읽기: text, sha256, 줄 끝,
  BOM), `/save`(base_sha256이 지금 파일과 다르면 409와 현재 sha256, 같으면 임시 파일 + `os.replace`, 원래 줄 끝·BOM 유지,
  본문 한도는 이 경로만 약 4 MiB), `/new`(패키지에 넣은 `static/planner_template.txt` = `examples/my_planner.py`, `xb`로 생성.
  `.py`가 아니라서 RacePlan 소스 해시·exe 소스 비교에 들어가지 않는다).
  거부: 절대 경로 아님, UNC(`\\`, `//`, `\/` 표기 모두), `.py` 아님·이름에 `:`(NTFS 스트림), 파일 자체가 링크·재분석 지점(상위
  폴더 링크는 따라가고 실제 경로로 검사), RacePlan 패키지·exe 폴더 안, UTF-8 아님, 단독 CR 줄 끝, 1 MiB 초과(연 핸들에서 MAX+1까지만
  읽음), 저장 시 읽기 전용·set-ID 파일, 모든 계정이 쓸 수
  있는(sticky 아닌) 폴더. CRLF·LF가 섞인 파일은 열되 "줄 끝 섞임"으로 보이고 저장하면 많은 쪽으로 통일한다. 저장과 새 파일은 서버
  안에서 한 번에 하나(lock)라 두 탭이 같은 버전을 저장하면 하나는 409. POSIX는 임시 파일에 원래 소유자·그룹·권한 비트를 연
  descriptor로 주고(못 주면 거부) 바꾼다. 실패한 새 파일 쓰기는 지운다. 읽기도 POST로 해 토큰 없는 GET으로 로컬 파일이 새지 않게 했다.
- 화면: 위쪽 `편집기` 버튼 → 오른쪽 패널(폭 조절). 경로·열기·새 파일, 최근 파일(localStorage 8개)과 켜 둔 watch 파일 선택,
  상태(저장됨·저장 안 됨·충돌, 줄 끝·BOM, watch 중), 충돌 시 "디스크 내용 다시 열기"/"내 내용으로 덮어쓰기"(그때 본 sha256 기준).
  저장 뒤 watch가 그 파일을 보면 "watch가 곧 다시 실행", 아니면 "이 파일로 새 실행"(새 실행 창에 파일을 넣고 클래스 찾기).
  실패한 작업 로그에서 열어 둔 파일의 traceback(`File "…", line N`)이나 불러오기 문법 오류(`(<이름>, line N)`)를 찾아 그 행으로
  이동. 저장 안 한 변경은 다른 파일 열기·창 닫기 전에 확인하고, 여는 요청 중 고친 내용도 다시 확인한다. 열기와 저장은 동시에 하지
  않고 응답은 보낸 문서가 그대로일 때만 반영한다. 내용이 디스크와 같으면(되돌린 편집 포함) 저장하지 않는다. 2xx인데 본문이 끊긴
  응답은 실패로 보고, 저장 결과를 모르면 다음 저장은 sha256 비교를 거친다.
- 한계: `plan()` 안에서 난 예외는 실행이 완료되고 해당 episode가 계획 오류로 기록되며 로그에 행 번호가 없어 이동 버튼이 없다.
  다른 프로그램이 sha256 확인과 교체 사이의 짧은 틈에 쓰면 그 내용은 덮일 수 있다. Windows ACL·POSIX 확장 ACL은 복사하지 않는다.
  연결된 네트워크 드라이브(문자 드라이브)는 허용한다(플래너 실행과 같은 사용자 선택). 같은 계정의 다른 프로세스는 위협 모델 밖이다.
실측(1600×900 headless Chromium, 한글 경로): 열기, 입력 후 Ctrl+S(CRLF 유지), 외부 변경 뒤 저장 → 충돌, 덮어쓰기, 문법 오류
실행 → "오류 6행으로 이동"이 그 행으로 이동, watch 켠 뒤 편집기 저장 → watch 실행 1 → 2회, 새 파일과 같은 경로 재생성 거부.
독립 리뷰(codex gpt-6.2-astra) 3회: 1차 FAIL(P0 늦은 저장 응답이 다른 파일 기준을 덮음, 두 요청의 확인·교체 경합, 열기 중 편집 유실,
권한 교체 등 10건) → 반영(부모 경로 바꿔치기·같은 계정 프로세스는 위협 모델 밖으로 기각). 2차 FAIL(되돌린 편집 재저장, 끊긴 2xx 본문,
POSIX 그룹·경로 기반 copymode) → 반영. 3차 FAIL(결과 모르는 저장 뒤 되돌림, 모든 계정이 쓰는 폴더의 임시 파일, set-ID 비트) → 반영.
조향 점검(fable-steward): 유지, P2 4건 반영(SECURITY 위협 모델 문구, README "UNC 경로", 두 저장 경합·set-ID·모든 계정 쓰기 폴더 테스트와
번들 MIT 단언, 기록 정정, 템플릿을 `planner_template.txt`로). 전체 pytest 363 passed, 1 skipped(POSIX 전용 테스트, Ubuntu CI에서 돈다).
커밋 `f8414f5`, push 뒤 CI run 47327427052 초록(Windows 3.13·Ubuntu 3.11·3.13 pytest, exe 빌드). Ubuntu에서 POSIX 테스트도 통과
(건너뜀은 Windows job object 4건뿐). 산출물 zip에 `static/vendor/codemirror.js`·고지·manifest, `planner_template.txt`,
`licenses/CodeMirror/LICENSES.txt`가 들어 있다. exe에서의 편집기 조작은 0.2.0 릴리스 검증표 6으로 확인했다(`docs/WINDOWS_EXE.md`).

## 보완 4: 지도 난이도 지표

`GET /api/difficulty?run=<id>&case=<id>`는 저장된 case 하나의 지도 난이도를 차량 기준으로 정규화해 돌려준다
(`src/raceplan/gui/difficulty.py`, 표시 기능이며 연구 차별점 3의 근거·진척이 아님). 입력은 저장된 것만 쓴다: manifest의 지도 경로(yaml·이미지 바이트를 기록된
sha256과 매번 다시 대조, 다르면 422), 시나리오 start·goal, 차량 폭·길이·축거, `simulation.max_steering_angle`. 플래너를 다시
계획하거나 주행하지 않는다. 결과는 (지도 sha256, start, goal, 차량) 기준으로 프로세스 안에 캐시(32개)한다.
- 지표(`metrics[]`, 각 `{key, label_ko, value, unit, note, level}`): 병목 폭(가장 넓은 8방향 격자 경로의 최소 2×여유 거리),
  병목 폭/차폭, 최소 측면 여유(차폭이 들어가는 최단 격자 경로의 최소 여유 거리 − 차폭/2), 필요 곡률(시선 단축한 경로의 각
  모서리에 접하는 가장 완만한 원호) 및 차량 최대 곡률 tan(최대 조향)/축거 대비 비, 우회 비율(기준 경로 길이/직선 거리), 점유율.
- `level`(easy·normal·hard) 기준은 모듈 docstring에 있다. 화면 읽기용 휴리스틱 기준이며 연구 결과나 검증된 실패 예측이 아니다.
- 응답에 `reference`(`kind`: `vehicle_width`·`free_cells`(차폭이 들어가는 경로가 없을 때)·`none`, `length_m`, `points`)가 있어
  기준 경로를 지도 위에 그릴 수 있다. 모르는 실행·case는 404, `run`·`case`가 없거나 두 번이면 400, 손상·지도 변경은 422.
- 한계: 셀 중심 해상도라 병목 폭은 실제 연속 틈보다 최대 약 한 셀 작게 나올 수 있다. 차량 길이·시작/목표 방향은 경로·곡률에
  넣지 않는다. 시선 단축은 1/4 셀 간격 표본으로만 검사한다. 실측: 데모 지도(12×8) 약 0.01 s, corridor_width gate 지도(80×41,
  0.1 m) 약 0.05 s. 여유 거리 계산이 점유 셀 수 × 전체 셀 수에 비례하므로 아주 큰 지도는 느려질 수 있다.
  테스트: `tests/test_gui_difficulty.py`.

## 보완 5: 실행 HTML 내보내기

`GET /api/export/report.html?run=<id>`는 저장된 단일 실행 또는 suite를 `raceplan-report`(`report.generate`)로 임시 폴더에서
같은 프로세스 안에서 만들고, 대표 PNG와 `provenance.json`을 data: URI로 넣은 HTML 파일 하나로 돌려준다
(`src/raceplan/gui/export.py`). 응답은 `text/html; charset=utf-8`, `Content-Disposition: attachment; filename="<실행 이름>-report.html"`
(ASCII 대체 이름과 RFC 5987 `filename*`). 모르는 실행은 404, 아직 `running`인 실행은 409, 손상된 저장 결과는 422(JSON `error`).
저장 결과 폴더에는 쓰지 않는다. 데모 실행(기본 planner 전체, seed 1개)의 파일은 약 83 KB. 테스트: `tests/test_gui_export.py`.
한계: 보고서는 요청마다 새로 만든다(캐시 없음). 실패하거나 일부만 끝난 실행도 보고서가 보여 주는 범위(완료된 case만)로 내보낸다.

## 보완 6: 계획 오류 위치·행렬 쪽 나눔·앱 창 (main, 2026-12-05, 0.3.0 애자일 단계)

사용자 지시(2026-12-05): "1이랑 3 묶어서 진행해줘, 나머지 항목들도 끝까지 구현해주고 내일 제출이라서 슬슬 프로젝트를 에자일로
완성하고 추후에 보완하는걸로". 최소 동작판을 먼저 내고 보완은 뒤로 미룬다.
- 계획 오류 위치: 사용자 플래너 `plan()` 예외의 traceback에서 RacePlan·표준 라이브러리·설치 패키지 밖의 가장 깊은 프레임을 Python
  형식(`File "<경로>", line N, in <함수>`)으로 `planning_error_location` 열에 적는다(`planners/execution.py`, `experiment.py`,
  suite 계획 표, 탐색기 에피소드). 결과 계약 오류처럼 RacePlan이 낸 오류는 빈칸. 메시지 열은 그대로다. Inspector의 계획 오류
  상자에 파일 이름·행과 `편집기에서 열기`(편집기 켜진 토큰 탭)가 있고, 누르면 그 파일을 열어 그 행으로 간다. 옛 결과(열 없음)는
  위치 없이 그대로 열린다.
- suite 행렬: case 열이 12개를 넘으면 12개씩 쪽으로 나누고 `‹ case a–b / n ›`로 넘긴다(새 overview면 첫 쪽).
- `--window`: Edge·Chrome을 `--app=<주소>`로 띄워 탭·주소창 없는 창으로 연다(`--no-browser`와 함께 쓸 수 없음). 없으면 기본 브라우저.
  Linux·macOS는 토큰이 명령줄에 보이지 않게 기존처럼 0600 전달 파일 주소를 넘긴다. macOS·Linux 배포는 PyPI(`docs/RELEASING.md`).
- 화면 연결: 보완 4의 지도 난이도는 Inspector의 접는 "지도 난이도 · 차량 기준"(case마다 한 번 읽음), 보완 5의 내보내기는 coverage
  옆 `리포트 ↓`.
실측(1600×900 headless Chromium, 공백·한글 경로): 일부러 오류를 내는 플래너 → Inspector에 `boom 플래너.py 9행`, 편집기에서 열기 →
그 행으로 이동, 지도 난이도 7개 지표 표시, 리포트 200(62 KB), 행렬 30 case → 1–12, 13–24, 25–30 쪽.
한계: 위치는 마지막 사용자 프레임 하나뿐(전체 traceback 아님). 행렬 쪽은 열(case)만 나누고 planner 행은 그대로.
