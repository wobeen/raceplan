# RacePlan 전체 계획과 진척 (ROADMAP)

이 문서는 전체 계획과 지금까지의 진척을 한 곳에 모은 기준점이다. 상세 이력은
[HANDOFF](dev/HANDOFF.md), 기능·연구 상태는 [기능 범위](FEATURE_SCOPE.md), 결과 목록은
[결과 안내](../results/README.md), 조향 점검과 방향 결정은 [STEERING](dev/STEERING.md)에 있다. 두 내부 작업 기록은 `docs/dev/`에 있다.
단계가 끝나거나 방향이 바뀌면 이 문서를 먼저 고친다.

마지막 갱신: 2026-12-05

## 목표와 차별점

RacePlan은 Dijkstra, A*, Hybrid A*와 사용자 플래너를 **같은 지도·차량·고정 controller**에서 폐루프로
비교하는 2D 주행 시뮬레이터다. 연구 차별점은 [선행연구와 연구 공백](LITERATURE_GAP.md) 2장에 근거한다.

1. 같은 controller에서 planner만 바꿔 경로 기하가 충돌·추종 오차·조향 포화에 주는 영향을 분리한다.
2. 검증 지도에서 정한 규칙이나 가중치를 미사용 지도에서 고정한 채 검증한다(사전 등록 held-out).
3. 환경 난이도를 차량 폭, 병목, 요구 곡률 같은 차량 기준 지표로 정규화한다.
4. 동일 map/query/seed 짝비교와 실패 유형 계층화로, 평균이 가리는 어려운 사례를 드러낸다.

이 네 가지를 해치는 방향은 [STEERING](dev/STEERING.md) 점검에서 "차별성 위험"으로 다룬다.

## 트랙별 진척

### A. 비교 엔진 (완료)

| 단계 | 내용 | 상태 |
|---|---|---|
| 기반 | baseline 3종, 공통 controller·simulator, seed·잡음, 배치 실행, 재현성 | 완료(10월) |
| 1 | 비교·분석·PNG 통합 명령 `raceplan-workflow` | 완료 |
| 2 | 사용자 플래너 오류 격리, 실측 계획시간 | 완료 |
| 3 | YAML 여러 시나리오 일괄 `raceplan-suite` | 완료 |
| 4 | 저장 결과 HTML 리포트 `raceplan-report` | 완료 |
| 5 | 새 환경 설치 검증, 결과 보관 기준 | 완료(11-05) |

### B. GUI·배포 (`docs/GUI_PLAN.md`)

| 단계 | 내용 | 상태 |
|---|---|---|
| GUI 1–4 | 결과 탐색기, 비교 분석, 실행 연결·watch, Windows exe | 완료, main 병합 |
| 보완 2-1–2-3 | suite 전체 보기, 연구 조건 실행, 실행 간 비교 | 완료, main 병합(11-21) |
| 배포 기반 | README, CI(Windows·Ubuntu pytest, exe 빌드) | 완료, main 병합(12-03, T3) |
| seed 지도 엔진 | seed → 지도·시나리오 생성기, CLI·GUI | 완료, main 병합(12-03, T3) |
| 첫 릴리스 0.1.x | GitHub Release, 깨끗한 PC 검증 | `v0.1.0` 공개(12-03, `86eb0d4`, CI 산출물 zip). LICENSE MIT. 깨끗한 PC 검증은 0.2.0 행으로 넘김 |
| 편집기 패널 | 탐색기 안 플래너 편집 → watch | 완료(12-04, 사용자 결정: CodeMirror 6 번들, 예제로 새 파일). `docs/GUI_PLAN.md` 보완 3 |
| 릴리스 0.2.0 | 편집기 패널 포함 | `v0.2.0` 공개(12-04, `2e4816e`, CI 산출물 zip, 검증표 1·2·5·6과 3·4 일부). 깨끗한 PC(Sandbox·새 VM) 검증은 남음 |
| 표준 벤치마크 세트 v1(기능용) | 같은 조건 비교용 고정 입력: `seed_maps` r1 3종 기본값·지도 seed 500–503·주행 0–2, `raceplan-benchmark` 생성·검증·suite 파일. 연구 근거 아님 | 완료(12-05, `docs/BENCHMARK.md`) |
| 0.3.0 애자일 단계 | 계획 오류 위치·편집기 이동, 지도 난이도 표시(연구 결과 아님), 실행 HTML 내보내기, suite 행렬 쪽 나눔, `--window` 앱 창, PyPI 배포 준비(업로드는 사용자 등록 뒤) | `v0.3.0` 공개(12-05, `d9751e8`, CI 산출물 zip, 줄인 exe 확인). `docs/GUI_PLAN.md` 보완 4–6 |
| 0.3.1 가독성 패치 | 실행 비교 표 묶음 머리글·설명·색, 지표 이름 풀어 쓰기 | `v0.3.1` 공개(12-06, `94db1b7`, CI 산출물 zip) |
| 추종기 선택 | Pure Pursuit·Stanley·적응 PP·후륜 피드백·LQR·MPC(OSQP, 선택 의존성), planner × 추종기 조합, 추종기 A/B 실행 비교, 사용자 조향 규칙 | `v0.4.0` 공개(12-06, `c056422`, CI 산출물 zip). `docs/TRACKERS.md`, `docs/TRACKER_PLAN.md` |
| 터미널 패널 | 탐색기 안 셸 | 보류 권장 |
| 다른 OS 배포 | Linux·macOS는 PyPI(pip)로, exe는 Windows만 | PyPI 준비 완료, 첫 업로드 대기 |

### C. 연구 (결론 한 줄씩)

| 시기 | 주제 | 결론 | 문서 |
|---|---|---|---|
| 10월 | clearance A*, 통로 폭, 회복 v1–v4, guard·접근 감속 | 성공률 개선 근거 없음, 연구 보관 | `RESEARCH_CYCLE_20261013.md`, `RECOVERY_20261013.md` |
| 11-03 | 방향-state A* | held-out에서 일반 개선 근거 부족 (기준: 팽창 없는 A*, 중심선 여유 0.10 m) | `TURN_AWARE_HOLDOUT.md` |
| 11-05 | 급회전 제곱 비용 | validation 도달률 회귀, 선택 없음 | `SHARP_TURN_DEVELOPMENT_20261105.md` |
| 11-23 | A* 경로 후처리(clearance·곡률 평활화) | held-out 사전 판정 통과, query 단위로는 A* 실패 11개 중 5개 복구, 승격 기준 미달 (기준: 팽창 없는 A*, 여유 0.10 m로 차체가 겹치는 경로) | `SMOOTHING_HOLDOUT.md` |
| 11-24 | 출발 lead-in 구제(정책 v2) | 선택 없음 | `LEADIN_RESCUE_DEVELOPMENT.md` |
| 11-25 | 구제 경로 검증 여유 상향 | 선택 없음, 검증 footprint 여유가 도달을 가르지 않음(스텝 ①·②의 중심선 여유 임계와는 긴장 관계, 미해명) | `MARGIN_RESCUE_DEVELOPMENT.md` |
| 11-25 | `leadin_rescue_k3` held-out | 불지지(순증 +2 < 4, 손실 0) | `LEADIN_HOLDOUT.md` |
| 12-02 | 주행 전 기하량 실패 규칙(조향 스텝 ①, 노출 68 query) | `selected`: LOMO BA 0.902 vs planner 기준 0.645(A*·fallback 139 단위 제외 시 0.882 vs 0.721). 규칙은 경로 국소 여유 지름(`bottleneck_w` = 2×중심선 최소 장애물 거리/차폭 ≤ 1.36) 중심, 통로 폭·환경 난이도 아님. held-out 전 | `FAILURE_RULE_DEVELOPMENT.md` |
| 12-02 | 실패 규칙 held-out(조향 스텝 ②, 신규 24 지도·47 query) | (a) `supported`: 본 planner BA 0.967 vs 기준 0.765(+0.20), bootstrap 하한 0.925. (b) 팽창 A* 도달 예측 정밀도 0.976 `confirmed`. 서술: 팽창 A* 46/47 도달(Hybrid 16/45, smoothed 30/47) | `FAILURE_RULE_HOLDOUT.md` |
| 12-02 | 통로 폭 통제 held-out(조향 스텝 ③′, 벽-틈 family 0.1 m, 24 지도·48 query) | (a) 임계 아래 실패 `supported`(25/30, 복제). (b) 1.61 W 통로의 임계 위 경로 도달 정밀도 0.41 `refuted`, 넓음 대조군 0.53 → 임계 위쪽은 family·해상도로 이전 안 됨. 이 분포에서 규칙 BA 0.67 < planner 이름 0.71 | `CORRIDOR_RULE_HOLDOUT.md` |
| 12-02 | 해상도 분리 held-out(조향 S2, 스텝 ② 생성기 family의 신규 지도를 0.1 m로, 24 지도·48 query) | 1차 임계 위 도달 정밀도 0.623 `refuted`(팽창 A* 단독 0.542, 26/48. 스텝 ② 표본 46/47과는 다른 지도이며 같은 지도 0.2 m 대조 없음). 2차 팽창 A* footprint 0 군 0.30 대 양수 군 0.71 `confirmed`, family 조건 충족. 본 planner 규칙 BA 0.85 > planner 이름 0.70 | `RESOLUTION_RULE_HOLDOUT.md` |
| 12-03 | footprint 접촉 증분 예측력 개발(조향 S3-D, 노출 ②·③′·S2 팽창 A* 127 단위, 새 주행 없음) | `not_selected`: 기준 L2 로지스틱(점 여유·곡률·우회도·family·해상도)에 접촉을 더한 cluster 제외 Brier gain 0.0009(기준 0.02), S2 지도 gain −0.004. S3-H 진행 안 함 | `FOOTPRINT_RULE_DEVELOPMENT.md` |

**연구 트랙 보류 (2026-12-03).** 조향 점검(**전환**)과 사용자 승인("ㅇㅇ T1 결과 정리 진행해줘, 루프로 끝까지")으로
연구 트랙을 보류하고, 최종 주장 범위를 [LITERATURE_GAP](LITERATURE_GAP.md) 8.3에 고정했다.

- 근거: 같은 계열에서 ③′(b) `refuted` → S2 1차 `refuted` → S3-D `not_selected`로 음성이 이어졌다. 질문도 스텝마다
  좁아졌다(planner 비교 → 팽창 A* 진단 → 노출 자료의 접촉 표시 하나).
- 재개 조건(모두 필요):
  - planner 쪽 새 후보가 있다. 같은 controller에서 planner를 짝비교하는 질문이어야 한다(차별점 1).
  - 새 사전 등록, 착수 전 조향 점검, 사용자 착수 승인을 거친다.
  - 새 평가는 미사용 자원만 쓴다. 연구 생성기(`results/leadin_holdout.py`·`results/corridor_rule_holdout.py`)의
    held-out seed 2387 이후, 주행 seed 81 이후다. 개발·점검용(3012 이후)과 테스트용(1989 이하) seed도 새 사전 등록에서 정한다.
    이 보존은 연구 평가에만 적용된다. GUI·seed 지도 엔진(`feature/seed-maps`)의 seed 사용은 저촉되지 않는다.
- 하지 않는 것: 노출된 스텝 ②·③′·S2·S3-D 자료(팽창 A* 127 단위 포함)의 추가 분석.
- 비권고 후보 (A) 팽창 A* 대 footprint 검사 A* 짝비교, (B) 같은 지도의 0.2 m·0.1 m 짝 주행은 그 자체로 재개 후보가
  아니다. (A)는 Nav2 SMAC의 방향 고려 footprint 검사 관행이라 신규성이 낮고 S3-D가 접촉의 증분을 보이지 못했다. (B)는
  arXiv:2609.12971(costmap 해상도)과 겹친다. 다시 제안하려면 착수 전 점검에서 신규성 근거를 새로 낸다.

공통 관찰(2026-12-02 조향 점검으로 정정):

- 11월 지도와 팽창 없는 기준에서는 어느 planner도 과반을 도달하지 못했다. held-out에서 Hybrid A*는 7/24 query였다.
  12-02 스텝 ②의 신규 지도에서는 팽창 A*가 46/47, smoothed가 30/47 도달했다.
- 기준 후처리 `smoothed_low_clearance`의 도달 episode는 Hybrid A*와 같거나 더 많았다(18/36 대 15/36,
  36/60 대 29/60, 39/72 대 19/72, 21/72 대 21/72).
- 구제 경로가 만들어진 query에서는 출발 직후 첫 모서리 충돌이 주된 실패였다(7 query). 그러나 거부
  query의 대부분은 검증을 통과한 구제 경로 자체가 없었다(held-out 16개 중 11개).
- 11월 연구는 inflation 0의 점-grid A*를 기준으로 썼다. 이 경로는 중심선 여유가 0.10 m로 W/2보다 작아 차체가
  기하적으로 겹친다. 따라서 11월의 "A* 대비" 개선·구제 수치는 여유 0.10 m 기준 대비 값이다.
- 차별점 3(차량 정규화): 경로 국소 여유 지름(`bottleneck_w`) 규칙은 스텝 ②에서 미사용 지도로 지지됐다.
  스텝 ③′(통로 폭 통제, 0.1 m)에서는 아래쪽(W/2 + 여유 미만이면 실패)만 재현됐다. 그 재현도 Hybrid A* 위주라
  planner 이름과 구별되지 않는다. 위쪽(임계 이상이면 도달)은 이전되지 않았다. 1.61 W와 2.26 W 사이의 통로 폭
  차이(17 대 19 단위, 도달 차 +0.11)는 등록 기준 0.25에 못 미쳤다. 1.29 W에서는 모든 planner가 도달 0이었다.

### D. 연구 절차·조향

| 항목 | 상태 |
|---|---|
| 정책 v2(사전 등록 → 독립 검토 → 1회 실행 → 결과 커밋, 승격 기준, 판정 템플릿) | 2026-12-03 T2로 main에 반영(`research/policy-v2-curvature` 병합). 이후 연구 스텝의 기본 절차 |
| Fable 조향 점검(`fable-steward`) | 2026-12-02 도입, 절차는 [STEERING](dev/STEERING.md) |

연구 트랙 최신 조향 판정: **전환**(2026-12-03, S3-D 결과 후). ③′(b)·S2 1차·S3-D로 이어진 연속 음성이다. 사용자 승인으로 T1(결과
정리), T2(정책 v2 main 반영)를 마쳤고, T3(기능·GUI 복귀)에서 배포·seed 지도 병합, v0.1.0, 편집기 패널, v0.2.0을 했다. 기능 단계의
최신 판정은 2026-12-05 0.3.0 제출 전 점검(수정 필요 → 반영, `docs/dev/STEERING.md`).

- S1: 결과 정리 갱신(LITERATURE_GAP 8.3)은 반영했다.
- S2: 스텝 ② 생성기 family의 신규 지도를 0.1 m로 래스터화한 held-out. 사용자 승인("ㅇㅇ S2 진행해줘, 루프로 끝까지")으로 완료했다. 1차 `refuted`, 2차 `confirmed`(`RESOLUTION_RULE_HOLDOUT.md`).
- S3: footprint 기반 규칙이다. S3-D(노출 자료만으로 증분 예측력 개발)는 사용자 승인("ㅇㅇ S3-D 진행해줘, 루프로 끝까지")으로 실행해 `not_selected`(gain 0.0009)였다(`FOOTPRINT_RULE_DEVELOPMENT.md`). S3-H는 하지 않는다.
- 연구 트랙은 보류 중이다. 기능·GUI 트랙은 T3로 재개한다(사용자 결정).

상세와 사용자 결정은 [STEERING](dev/STEERING.md)에 있다.

## 결정 대기 (사용자)

1. 연구 트랙: 보류(2026-12-03, C절 재개 조건). T1·T2 완료, T3 첫 단위(기능 브랜치 병합·LICENSE MIT·v0.1.0 릴리스) 완료.
2. T3 다음 단위: 깨끗한 PC 검증(사용자 직접, 실패하면 다음 패치), PyPI 첫 업로드(Trusted Publisher 등록, `docs/RELEASING.md`),
   그다음 보완 단계. 편집기(12-04)와 0.3.0 애자일 단계(12-05)는 완료. 터미널 패널은 보류 권장 유지.
3. 추종기 선택: 구현·`v0.4.0` 공개 완료(12-06). 깨끗한 PC 검증은 2와 같이 남음.

## 자원 소진 현황

seed·입력 소진 표는 [HANDOFF](dev/HANDOFF.md) 맨 위 절에 있다. 미사용으로 보존하는 자원은 연구 생성기의 held-out seed 2387
이후와 주행 seed 81 이후다(11–13, 21–23, 31–33, 41–43, 51–53, 61–63, 71–73은 사용함). 연구 재개 전에는 연구 평가에 쓰지
않는다. 범위와 예외는 C절 재개 조건에 있다.

seed_maps 500–515는 기능 벤치마크 v1용으로 노출했다(사용 500–503, 거부 0개). 연구 보존 2387 이후·주행 81 이후는 변동 없다.
seed_maps 600–603(3종 기본값)은 추종기 기본 게인 조정용으로 노출했다(2026-12-06, `docs/TRACKERS.md` 3절).
