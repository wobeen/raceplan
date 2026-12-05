# 기능 범위 정리 — 2026-11-04

기본 사용 흐름은 비교 실행 → 저장 결과 분석 → PNG 생성이다.
이번 정리는 사용자 진입점과 개발 우선순위를 정돈한다.

| 구분 | 기능 | 처리 |
|---|---|---|
| 핵심 | Dijkstra / A* / Hybrid A* | 기본 비교 대상으로 유지 |
| 핵심 | 사용자 Planner 로더·같은 seed 비교 | 유지 |
| 핵심 | 공통 차량·제어·충돌·잡음 | 유지 |
| 핵심 | CSV·manifest·분석·PNG | 기본 안내의 단일 흐름으로 통합 |
| 기능 | 표준 벤치마크 세트 v1(`raceplan-benchmark`, `benchmarks/v1/`) | 같은 조건에서 planner를 돌려 보기 위한 기능용 고정 입력(`seed_maps` r1 3종 기본값·지도 seed 500–503·주행 0–2). 연구 근거 아님(held-out 아님, 사전 등록·독립 검토 없음). [BENCHMARK](BENCHMARK.md) |
| 기능 | 지도 난이도 지표(탐색기 Inspector, `/api/difficulty`) | 저장된 지도·차량으로 병목·여유·곡률·우회·점유율을 보여 주는 표시 기능. 쉬움·보통·어려움은 경험 기준이며 연구 결과·근거 아님 |
| 연구 보관 | Clearance A* | 성공률 개선 없음. 기본 기능·개발 우선순위에서 제외 |
| 연구 보관 | 방향-state A*·가중치 0·급회전 제곱 비용 | 기존 후보는 validation 회귀·evaluation 일부 성공. 제곱 비용 후속 후보도 validation 도달률 회귀로 중단. 기본 플래너 채택 보류 |
| 연구 보관 | A* 경로 후처리(clearance·곡률 평활화) | 개발 비교 목표0.30 선택 후 신규 6지도 held-out에서 사전 판정 통과(15승0패). query 단위로는 A* 실패 11개 중 5개 복구, 무회귀 근거 1 query. 채택률6/12·곡률 거부가 남아 기본 채택 보류. 정책 v2: lead-in 구제·여유 상향 개발 비교 선택 없음, `leadin_rescue_k3` held-out(seed 2000–2107) 불지지(순증 +2 < 4, 손실 0) |
| 연구 보관 | 주행 전 기하량 실패 규칙(조향 스텝 ①–S3-D, 2026-12-02–03) | 경로 국소 여유 규칙(`bottleneck_w` ≤ 1.364이면 미도달)이 같은 생성기·0.2 m 미사용 지도의 본 planner(Hybrid A*·smoothed) 단위에서 지지(스텝 ②). 위쪽("임계 이상이면 도달")은 벽-틈 family(③′)와 0.1 m 신규 표본(S2)에서 반증, footprint 접촉의 증분 예측력은 등록 기준 미달로 확인되지 않음(S3-D). 기능으로 쓰지 않는다. runner는 `results/*_rule_*.py`, 판정 문서는 `docs/*_RULE_*.md`, 최종 주장 범위는 [LITERATURE_GAP](LITERATURE_GAP.md) 8.3. 연구 트랙 보류(재개 조건은 [ROADMAP](ROADMAP.md) C절) |
| 연구 보관 | guard·회복 v1~v4·접근 감속 | Python API와 과거 실험에 유지. 기본 CLI는 비활성 |
| 호환 도구 | compare / plot_comparison | 계획만 보는 기존 명령 유지. 기본 안내는 저장 결과 기반으로 통일 |
| 연구 보관 | 날짜별 suite·runner·봉인 교정 | 재현·감사 목적으로 원래 경로 유지 |

## 정리한 내용

README 두 언어판에서 중복 설명·과거 테스트 수·오래된 다음 작업·실험별 실행 명령을
걷어냈다. 이전 내용은 archive에 보존했다. results 안내도 현재 핵심 출력과 과거
실험 목록을 구분한다. 연구 스텝의 착수는 [커밋·연구 절차](COMMIT_PLAN.md)의 승인 규칙을
따르며, 다음 개발은 사용자가 필요한 기능과 실제 사용자 플래너를 기준으로 정한다.

## 승격 기준 (2026-11-24, 정책 v2. 2026-12-03 main 반영)

연구 후보는 연구 보관 → 권장 예제 → 내장 planner 순서로만 승격한다. 권장 예제 이상은
아래를 모두 만족해야 한다.

- 서로 독립인 사전 봉인 held-out을 2회 이상 통과한다. 각 평가는 24 query 이상이고,
  기준 planner(A*)가 성공하는 query가 30% 이상 포함된다.
- query 단위로 A* 성공 query에서 패배 0, 전체 도달률 순증 +25%p 이상이다.
- Hybrid A* 대비 query 단위 net ≥ 0이다.
- 후처리형 후보는 채택률 75% 이상이다. 계획시간 P95는 계획 timeout의 25% 이하다.
- 독립 검토 승인과 결과 커밋 시점의 전체 pytest 통과 기록이 있다.

내장 planner 승격은 위에 더해 기본 CLI·GUI·문서 영향 검토를 별도 기능 스텝으로 진행한다.

## 판정 규칙 템플릿

모든 개발 선택·held-out 판정 규칙은 실행 전에 다음 항목을 문서와 runner에 함께 적는다.

- **분석 단위**: query. 같은 query의 seed는 독립 표본이 아니다. query 결과는 seed 과반
  도달 여부이며, seed 단위 수치는 보조로만 보고한다.
- **비교 기준과 층**: 무회귀를 볼 기준 planner와, 그 planner가 성공한 query 수의 최소치.
  최소치에 못 미치면 판정은 "판단 불가"다.
- **최소 효과크기**: 순증 query 수 또는 비율의 하한.
- **선택 순서**: 실제로 적용할 순서 그대로(예: 패배 0 → 순증 → 채택률 → 계획시간).
- **판정별 후속**: 통과·불통과·판단 불가 각각에서 다음 행동.

## 연구 코드의 보존 이유

실행 소스와 경로가 기존 protocol/seal의 hash 검증 대상이다. 파일 이동·삭제나
코드 축소는 봉인된 결과의 재현 확인을 깨뜨릴 수 있다. 현재 정리에서는 실행 코드를
변경하지 않고, 검증된 기본 동작과 연구 기록을 유지했다.

이전에 생성한 raw 데이터·PPTX·중간 결과는 사용자 자료로 유지했다.
기능을 물리적으로 삭제하는 후속 작업에는 재현 자료를 포함한 별도 보관 방식이 필요하다.

## 연구 기록

- [사용자 플래너 인터페이스](CUSTOM_PLANNER_COMPARISON.md)
- [방향-state 후보](TURN_AWARE_CANDIDATE.md)
- [신규 split 평가와 query identity 정정](TURN_AWARE_HOLDOUT.md)
- [급회전 제곱 비용 개발 비교](SHARP_TURN_DEVELOPMENT_20261105.md)
- [A* 경로 후처리 개발 비교](SMOOTHING_DEVELOPMENT_20261123.md)
- [A* 경로 후처리 신규 지도 held-out](SMOOTHING_HOLDOUT.md)
- [출발 lead-in 구제 개발 비교 (정책 v2)](LEADIN_RESCUE_DEVELOPMENT.md)
- [구제 경로 검증 여유 상향 개발 비교 (정책 v2)](MARGIN_RESCUE_DEVELOPMENT.md)
- [`leadin_rescue_k3` held-out (정책 v2)](LEADIN_HOLDOUT.md)
- [회복 정책과 과거 결과](RECOVERY_20261013.md)
- [이전 한국어 README](archive/README.before_cleanup_20261104.md)
- [이전 영어 README](archive/README.en.before_cleanup_20261104.md)
