# footprint 접촉의 증분 예측력 개발 (조향 S3-D, 사전 등록)

상태: **사전 등록**. 결과 없음. 절차는 스텝 ①과 같다(노출 자료 개발, 새 계획·주행 없음).

1. 이 문서·runner·테스트를 커밋하고 독립 검토를 받는다.
2. 검토가 "실행 가능"이면 그 커밋에서 runner를 한 번 실행한다.
3. 결과를 커밋하고 조향 점검을 받는다.

## 배경과 승인

- S2(`docs/RESOLUTION_RULE_HOLDOUT.md`)의 2차 등록 예측이 `confirmed`였다. 팽창 A* 경로에서 footprint 여유 0인 단위는
  6/20, 양수인 단위는 20/28 도달했고, 두 적격 family에서 같은 방향이었다.
- 다만 footprint 0은 곡률·우회도와 함께 움직였다. 방향을 고려한 footprint 검사 자체는 costmap_2d·Nav2의 기존
  관행이다. 그래서 결과 후 조향 점검(2026-12-03, **조정**, fable 429로 codex 대체)은 질문을 좁혀 권고했다.
  - 질문: 이미 쓰는 기하량에 footprint 접촉 표시 하나를 더하면 도달 예측이 나아지는가.
  - 자료: 노출된 스텝 ②·③′·S2 저장 결과만 쓴다.
  - 검증: 지도 단위 제외 검증으로 사전 등록한다.
- 사용자는 2026-12-03 "ㅇㅇ S3-D 진행해줘, 루프로 끝까지"로 승인했다.

## 질문

팽창 A* 경로의 폐루프 도달을 예측할 때, 기준 모형(점 여유 `bottleneck_w`, 곡률 `curvature_ratio`, 우회도 `detour`,
family, 해상도)에 footprint 접촉 표시(`min_clearance_w` = 0)를 더하면 지도 cluster 단위 제외 검증의 Brier 점수가 0.02 이상
낮아지는가.

### 예상 (미리 공개)

- **예상 판정은 등록하지 않는다(예상 없음).** 결과 보고에서 "예상대로"·"예상과 반대"라는 표현을 쓰지 않는다.
- 저자가 이미 본 노출 서술은 다음과 같다(모델 적합은 하지 않았다).
  - 접촉/비접촉 단위 도달: 스텝 ② 6/7 대 40/40, 스텝 ③′ 5/23 대 9/9, S2 6/20 대 20/28.
  - S2 family별(접촉 대 비접촉): slalom 1/10 대 5/6, staggered 2/7 대 8/9, offset_islands 3/3 대 7/13.
  - S2 비접촉 여유 구간별 도달은 비단조다(0–0.06 7/11, 0.06–0.2 7/8, 0.2 초과 6/9).
  - S2에서 접촉 단위의 곡률은 8.5, 비접촉은 6.0이다. 우회도는 1.29 대 1.12다.
  - 스텝 ③′에서 실패 단위의 곡률은 8.8, 도달 단위는 6.5다. 우회도는 1.43 대 1.18이다. 구간별 도달은 중간 6/16, 넓음 8/16이다.
- **상한 산술(착수 전 점검이 공개 집계로 계산)**: "출처별 절편만" 대 "출처×접촉"의 표본 내 Brier 차는 ② 0.003,
  ③′ 0.124, S2 0.042다. 지도 가중 합은 약 0.048이고, 그중 약 65%가 ③′ 몫이다. ③′를 빼면 약 0.022로 기준 0.02와
  거의 같다. 곡률·우회도가 이 상한의 약 58% 이상을 흡수하면 `not_selected`다. 즉 판정은 미리 정해지지 않지만
  `selected` 쪽으로 기울어 있고, `selected`가 가설을 처음 본 표본(③′)으로 날 수 있다. 그래서 S2 지도만의 gain을
  함께 고정한다(판정 절).
- 등록 전에 출처별 단위 수, 지도 수, 도달 수, 접촉 수를 셌다. 모두 이전 결과 문서에 공개된 값이며, runner는 이 값과
  다르면 중단한다.

## 입력 (모두 커밋됨, 노출됨)

| 출처 | 폴더 | 격자 | family | 팽창 A* 계획 단위 | 지도 |
|---|---|---|---|---|---|
| `step2` | `results/analysis/failure_rule_holdout_20261202` | 0.2 m | `queries.csv`의 3 family | 47 | 24 |
| `step3p` | `results/analysis/corridor_rule_holdout_20261202` | 0.1 m | `wall_gap`(고정. `queries.csv`의 family 열은 통로 구간) | 32 | 16 |
| `s2` | `results/analysis/resolution_rule_holdout_20261202` | 0.1 m | `queries.csv`의 3 family | 48 | 24 |

- 각 출처의 `drive/labelled.csv`와 `predict/queries.csv`, 단위마다 `predict/paths/<case>.json`(raw A* 경로, cluster용)을
  읽는다. 모두 추적 파일이어야 한다. sha256은 저장소 기준 상대경로 키로 기록한다(S2 정정 부록의 경로 기준 지적 반영).
- 단위·지도·도달·접촉 수가 위 표·아래 절과 다르면 중단한다(`aborted`).
- 특징은 각 스텝의 predict 단계가 저장 경로에서 계산해 커밋한 값을 그대로 쓴다. 다시 계산하지 않는다.

## 단위와 라벨

- 단위: 팽창 A*(`astar_inflated`)가 계획에 성공한 query. 스텝 ②에서 raw A*와 경로가 같은 5개도 포함한다. 이 질문은
  planner 비교가 아니라 경로 기하와 도달의 관계라서, `primary` 여부를 묻지 않는다.
- 라벨: 3 seed 중 2 이상 도달.
- 계획 실패(스텝 ③′ `no_path` 16개)는 경로가 없어 빠진다.
- 예상 규모: 127 단위, 64 지도, 도달 86·실패 41, 접촉 50(출처별 7·23·20).

## 모형 (사전 고정)

| 항목 | 값 |
|---|---|
| 기준 특징 | `bottleneck_w`, `curvature_ratio`, `detour`, `resolution_0_1`(0.1 m면 1), `family_slalom_walls`, `family_staggered_windows`, `family_wall_gap`(기준 범주 offset_islands) |
| 후보 특징 | 기준 + `contact`(`min_clearance_w` ≤ 0이면 1) |
| 모형 | L2 로지스틱 회귀. 목적함수 Σ(−로그우도) + (1.0/2)‖β‖²(절편 제외). 학습 fold에서 모표준편차로 표준화(표준편차 0인 열은 0). Newton법 + 목적함수 감소 기준 step halving(최대 40회), 수렴 1e-10, 최대 100회 |
| 검증 | 지도 cluster 단위 제외. 같은 raw A* 경로(x, y를 1e-9로 반올림)를 공유하는 지도는 한 cluster로 묶어 함께 뺀다(스텝 ② 결과의 "복제 query는 한 cluster로" 교훈, ③′ `clusters`와 같은 방식). 지도 id는 출처별로 구분한다. 점수는 여전히 지도별 |
| 점수 | 지도별 Brier 점수(그 지도 단위들의 (p − y)² 평균)를 지도 동일 가중으로 평균 |
| 증분 | gain = 기준 점수 − 후보 점수 |

벌점 1.0은 고정값이다. 조율하지 않는다.

## 판정 (결과를 보기 전에 고정)

| 조건 | 판정 |
|---|---|
| 도달 또는 실패 단위 < 8, 접촉 또는 비접촉 단위 < 8, 접촉 4개 이상인 출처 < 2 | `untested` |
| gain ≥ 0.02 (허용오차 1e-9) | `selected` |
| 그 밖 | `not_selected` |
| 실행 중 예외, 입력 수 불일치, 경로 파일 비추적 | `aborted`(출력 폴더에 `aborted.json`) |

`decision.json`이 있으면 그 판정이 유효하다. 판정 뒤 `models` 단계에서 예외가 나 `aborted.json`도 남으면, 고정 모형이 없다고
기록하고 재실행하지 않는다(`selected` + 근거 참이어도 S3-H는 그 사실을 안고 별도 결정).

| 조건 | 판정 |
|---|---|
| `labelled.csv`·`queries.csv` 비추적, 트리 수정, HEAD ≠ 사전 등록 커밋 | 실행 전 거부(출력 없음) |

예상 규모(위 단위와 라벨 절)로는 `untested` 조건에 걸리지 않는다. 판정은 `selected` 또는 `not_selected`로 갈린다.

S3-H 근거 조건(사전 고정): `selected`이고, 같은 cluster 제외 예측으로 S2 지도만 계산한 gain(`confirmation_gain`, 재적합 없음)도
0.02 이상일 때만 `evidence_for_holdout`이 참이다. S2는 접촉 연관을 사전 등록으로 확인한 유일한 출처다.

### 해석 (고정)

| 판정 | 해석 | 후속 |
|---|---|---|
| `selected` + `evidence_for_holdout` | 노출 단위에서 footprint 접촉이 기준 모형보다 등록 기준 이상 예측을 개선했고, S2 지도에서도 그렇다. 두 모형을 `models.json`에 고정한다(`frozen` 참). **검증이 아니다** | S3-H(새 seed 2387 이후, 주행 81–83)는 별도 사전 등록·검토·조향 점검·사용자 승인 |
| `selected`, `evidence_for_holdout` 거짓 | 합친 gain은 기준을 넘었지만 S2 지도에서는 못 넘었다. 가설을 처음 본 ③′ 표본이 이끈 결과다. S3-H 근거로 쓰지 않는다. `models.json`의 `frozen`은 거짓 | 결과 정리 후 기능·GUI 복귀를 기본으로 검토(`follow_up`도 이 문구) |
| `not_selected` | 기준 모형을 넘는 접촉의 증분이 등록 기준에 못 미쳤다. 기준 특징이 연관을 설명한다고 주장하지 않는다(검정력 부족이나 출처 간 방향 차이로도 gain이 작게 나온다) | 음성 기록. S2 1차 `refuted`에 이은 연속 음성이므로 필수 시점 3으로 보고 결과 정리 후 기능·GUI 복귀를 검토 |
| `untested` | 표본이 부족하다 | 기록만 |

- 결과를 본 뒤 특징·벌점·점수·기준을 바꾸지 않는다. 같은 입력으로 재실행하지 않는다.
- `selected`여도 "footprint 접촉이 실패 원인"이라고 주장하지 않는다. 연관의 증분 예측력만 말한다.
- 기준 모형의 계수는 해석하지 않는다(`bottleneck_w`와 해상도, `family_wall_gap`과 출처가 거의 같다).

## 조향 권고와의 차이 (결과 보기 전)

| 항목 | 권고 | 이 등록 | 이유 |
|---|---|---|---|
| 모형 | "동일한 정규화·규제 로지스틱 회귀" | L2 벌점 1.0, 목적함수·표준화·Newton(step halving) 명시 | 조율 없는 고정값. 준분리 자료에서도 수렴 |
| 접촉 정의 | 접촉 표시 하나 | `min_clearance_w` ≤ 0 | S2 2차와 같은 정의 |
| 단위 | 팽창 A* | 스텝 ②의 raw A*와 같은 경로 5개 포함 | 경로 기하와 도달의 관계라 planner 비교용 `primary` 구분이 필요 없다 |
| ③′ family | 명시 없음 | `wall_gap` 고정 | ③′ `queries.csv`의 family 열은 통로 구간값이다 |
| `untested` 하한 | 명시 없음 | 클래스 8, 접촉·비접촉 8, 접촉 4개 이상 출처 2 | 다른 스텝의 하한 관례 |
| D 단계 bootstrap | H에서만 하한 > 0 | D에서는 서술만 | 권고대로 D는 선별 단계 |
| S2 근거 조건 | 없음 | `confirmation_gain` ≥ 0.02일 때만 S3-H 근거 | 착수 전 점검 P1 |
| 검증 fold | 지도 단위 제외 | 같은 raw A* 경로를 공유하는 지도 cluster 단위 제외(점수는 지도별) | 1차 독립 검토 P2(스텝 ② 복제 query 교훈). 빼는 범위만 넓어지고 라벨과 무관 |

## 착수 전 점검 반영 (2026-12-03, `fable-steward`, 유지·조건부)

| 지적 | 반영 |
|---|---|
| P1 `selected`가 발견 표본(③′) 주도로 날 수 있음 | `confirmation_gain`(S2 지도 gain)과 `evidence_for_holdout`, 해석 행 `selected_discovery_driven` 고정. 상한 산술을 예상 절에 공개 |
| P2 `not_selected` 해석 과함 | "설명된다고 주장하지 않는다"로 낮추고 runner 문구와 맞춤 |
| P2 권고와의 차이 절 없음 | 위 표. 목적함수 명시 |
| P2 노출 공개 불완전 | S2 family별, 여유 구간, ③′ 구간 도달 추가 |
| P2 수치 실패로 1회 실행 소진 위험 | step halving 추가, 준분리·이상값 수렴 테스트 |
| P2 family 값 미검증 | 등록 4종 밖이면 중단, 테스트 |
| P2 기록 누락 | HANDOFF·ROADMAP·STEERING에 승인 문구와 점검 행 |
| P3 | `protocol_start.json`을 적합 전에 기록. 표준화 누출·지도 수·라벨 공백·비유한 값·접촉 < 8·비추적 입력 테스트. 출처별 도달·접촉 수 불일치 시 중단 |

## 서술 지표 (판정에 쓰지 않음)

- 지도 단위 bootstrap(2000회, seed 0, cluster가 아니라 지도를 다시 뽑음)으로 지도별 gain 평균의 95% 구간. cluster 수.
- 0.5 임계 BA(기준·후보).
- 출처별 LOMO 점수, 출처 하나를 빼고 학습한 점수(leave-one-source-out). 특히 `s2`를 `step2`·`step3p`로 예측한 점수.
- 접촉 하나만 쓴 모형의 LOMO 점수.
- 전체 자료로 적합한 두 모형의 표준화 계수.

## 실행

```powershell
.venv/Scripts/python.exe results/footprint_rule_development.py `
  --output-dir results/analysis/footprint_rule_development_20261203 --prereg-commit <사전 등록 최종 커밋 = 실행 시점 HEAD>
```

- runner는 추적 파일이 수정된 트리, HEAD가 사전 등록 커밋 자체가 아닌 경우, 입력 CSV가 추적 파일이 아닌 경우를 실행 전에
  거부한다. `--prereg-commit`에는 `HEAD`가 아니라 검토받은 커밋 hash를 그대로 넘긴다.
- 출력: `run_start.json`, `protocol_start.json`(입력·소스 해시, 적합 전), `units.csv`(단위·특징·LOMO 확률), `decision.json`,
  `models.json`(전체 자료 적합 계수), `protocol.json` 순서로 쓴다. 예외면 `aborted.json`(판정 뒤 `models` 단계에서 나면
  `decision.json`은 남는다).
- 결과 커밋 전 전체 pytest를 돌린다. 실제 입력은 등록된 1회 실행에서만 읽는다(테스트는 합성 입력만 쓴다).

## 한계

- 단위 127개, 지도 64개로 작다. 한 지도의 두 query는 상관이 있다. 같은 raw A* 경로를 공유하는 지도는 cluster로 묶지만,
  비슷하지만 같지 않은 지도는 묶이지 않는다.
- 접촉 50개 중 23개가 스텝 ③′(벽-틈 family, 0.1 m)이고, 그 출처는 `family_wall_gap`과 같다. family·해상도 지표가
  출처 차이를 흡수하므로, 증분은 출처 안의 접촉 차이에서 나와야 한다.
- 팽창 A* `bottleneck_w`는 해상도별로 거의 상수(0.1 m에서 1.61)라 해상도 지표와 거의 같다. L2 벌점이 공선성을 다룬다.
- footprint 0은 "계획 경로를 0.05 m 간격으로 표본화해 접선 방향에 놓은 차체의 최소 여유가 0"이라는 뜻이다. 실제 주행
  충돌 위치가 아니다.
- 고정 controller·차량 1종이다. 다른 planner(Hybrid A*·smoothed)는 다루지 않는다.
- 모든 라벨이 노출돼 있어 이 결과는 후보 선별이다. 검증은 S3-H에서만 한다.

## 독립 검토

사전 등록 커밋 `62f04c5` 뒤 받는다. codex(`openai-codex/gpt-6.2-astra`)를 먼저 쓰고, 안 되면 `anthropic/claude-opus-5-5`를 쓴다.

### 1차 검토 (`62f04c5`, codex 사용량 한도로 claude-opus-5-5): 수정 후 재검토

| 지적 | 조치 |
|---|---|
| P1 `selected`이지만 근거 조건 거짓일 때 `follow_up`·`frozen`이 S3-H 쪽으로 남음 | `FOLLOW_UP['selected_discovery_driven']` 추가, `frozen` = `evidence_for_holdout`. 테스트가 `follow_up`·`frozen` 확인 |
| P2 LOMO가 같은 경로를 공유하는 다른 지도를 묶지 않음(스텝 ② 교훈 미반영) | raw A* 경로가 같은 지도를 cluster로 묶어 함께 뺌. 경로 파일 해시·추적 검사, cluster 테스트 |
| P2 문서와 동작 불일치(비추적 입력의 처리, docstring 접촉 정의) | 판정 표에 실행 전 거부와 `aborted`를 나눠 적음, docstring `<= 0` |
| P3 수렴 판정이 감쇠된 step 크기를 봄 | 전체 Newton step 크기로 판정 |
| P3 서술 지표 예외가 판정을 `aborted`로 만듦 | 서술 지표 예외는 `descriptive.error`로만 기록 |
| P3 `--prereg-commit HEAD` | 실행 절에 hash를 그대로 넘기라고 적음 |
| P3 테스트 약함·누락 | 준분리 단언 강화, 비접촉 < 8 단독, 출처마다 접촉 < 4 경우 추가 |

### 2차 검토 (`f01c11f`, codex 사용량 한도로 claude-opus-5-5): 실행 가능(조향 기록 조건)

| 지적 | 조치 |
|---|---|
| P1 없음 | — |
| P2 fold 정의 변경(지도 → cluster)이 착수 전 점검의 "판정식이 바뀌면 실행 전 재점검"에 걸림 | 실행 전에 `fable-steward` 짧은 재점검을 받고 `STEERING.md`에 기록 |
| P3 판정 문자열에 "leave-one-map-out" 잔존 | "held-out-cluster predictions"로 수정 |
| P3 검토 커밋과 실행 커밋의 차이 | 결과 절에 `git diff --stat` 기록 |
| P3 `frozen` 테스트가 상수 결함을 못 잡음 | 근거 플래그 참·거짓 두 경우로 `models.json` 확인 |
| P3 판정 뒤 전체 적합 예외가 판정을 잃게 함 | `decision.json`을 `models.json`보다 먼저 씀 |
| P3 bootstrap 단위가 지도 | 서술 지표 절에 명시 |
