# 실패 규칙 held-out 검증 (조향 스텝 ②)

상태: **완료. (a) `supported`, (b) `confirmed`**(2026-12-02). 사전 등록 `ddb2c5d`, 예측 커밋 `134c97f`.
결과는 `results/analysis/failure_rule_holdout_20261202/`(predict/, drive/)에 있다. 아래 "결과" 절 위의 내용은 실행 전에
고정한 그대로다. 절차는 다음 순서로 진행했다.

1. 이 문서·runner·plugin·테스트를 커밋하고 독립 검토를 받는다.
2. `predict` 단계를 한 번 실행하고, 예측 파일을 커밋한다.
3. `drive` 단계를 한 번 실행한다.

## 배경과 승인

- 스텝 ①(`docs/FAILURE_RULE_DEVELOPMENT.md`)은 노출된 68 query에서 주행 전 기하량 규칙을 `selected`했다.
  - 고정 규칙은 `results/analysis/failure_rule_development_20261202/rule.json`이다.
  - 결과는 지도 단위 LOMO BA 0.902, planner 기준 0.645였다.
  - 규칙은 사실상 `bottleneck_w` ≤ 1.364이면 미도달이다. 이 값은 2 × 경로 중심선의 최소 장애물·경계 거리 / 차폭이다.
- 결과 후 조향 점검(2026-12-02) 판정은 **유지(조건부)**다. 이 등록은 그 점검의 스텝 ② 설계 권고를 따른다.
- 착수 전 조향 점검(2026-12-02)도 **유지(조건부)**였다. 지적한 P1 1건과 P2 5건을 이 문서와 runner에 반영했다(아래 표).
- 사용자는 2026-12-02 "ㅇㅇ 스텝 2 진행해줘, 루프로 끝까지 해줘"로 착수를 승인했다.

## 질문

- **(a) 판정 질문**: 스텝 ①에서 고정한 규칙이 처음 보는 지도에서, 스텝 ①에 있던 planner(Hybrid A*, smoothed)의
  폐루프 도달을 planner 이름보다 잘 예측하는가.
- **(b) 일반화 질문**: 처음 보는 planner(팽창 A*)에서 규칙의 "도달" 예측이 맞는가.

## 고정한 것 (결과를 보기 전)

| 항목 | 값 |
|---|---|
| 규칙 | `rule.json` sha256 `371bc17f…ecc6d`. 재적합·임계 조정 금지. runner가 hash를 확인한다 |
| 특징 코드 | `results/failure_rule_development.py`의 `path_features`를 그대로 import한다(수정 금지) |
| 기준 모형 | 스텝 ① `features.csv`(sha256 `9fabab8f…46234`) 전체로 맞춘 클래스 균형 planner별 다수결. 결과: astar 미도달, hybrid_astar 미도달, smoothed_low_clearance 도달, astar_inflated(처음 보는 이름) 도달 |
| 생성기 | `results/leadin_holdout.py`의 `generate`(개발 생성기와 같은 분포, family는 seed 순환) |
| 지도 seed | 2108부터 순서대로 훑어 family마다 신규 지도 8개, 총 24개. 2000–2107은 lead-in held-out이 썼다 |
| 신규성 | 커밋된 yaml inventory, 개발·smoke 생성 지도(1000–1011, 1997–1999), 2000–2107에서 생성한 모든 지도, 이 runner의 smoke seed 1995·1996과 비교한다. exact map/query hash와 점유 셀 IoU ≥ 0.9이면 건너뛰고 기록한다(재추첨 없음) |
| query | 지도마다 생성기의 두 query를 모두 쓴다(최대 48). 층화·선택 없음. 생성 불가 query는 기록만 한다 |
| 주행 seed | 51, 52, 53 (새 값). 잡음은 이전 스텝과 같다(`development.NOISE`) |
| planner | `astar`, `astar_inflated`, `hybrid_astar`, `smoothed_low_clearance`. 계획 timeout은 2.0 s |

### 팽창 A* (`results/inflated_astar_planner.py`)

- 물리 지도의 팽창 사본에서 A*를 돌린다. 팽창 사본은 계획에만 쓰고, 주행과 충돌 판정, 특징 계산은 모든 planner가
  물리 지도를 쓴다.
  - `experiment --inflation-radius`는 계획과 주행이 팽창 격자를 공유하므로 쓰지 않는다.
  - drive 단계는 각 주행 manifest의 `inflation_radius_m`이 0인지 확인한다.
- 반경은 0.29 m다.
  - 해상도 0.2 m에서 셀 중심 반경이 [0.283, 0.4) m이면 모두 같은 격자가 된다. 점유 셀의 8-이웃을 정확히 막는다
    (0.283은 대각 셀 중심 거리다).
  - 그러면 모든 자유 셀 중심과 인접 자유 셀 사이 선분이 물리 장애물에서 W/2 = 0.155 m 이상 떨어진다.
  - 반경 0.2 m는 4-이웃만 막아서, 대각 모서리까지의 여유가 0.141 m(W/2 미만)로 남는다.
- **공개**: 이 반경은 규칙 임계(1.364)를 아는 상태에서 차량 기준으로 골랐다.
  - 팽창 A* 경로는 팽창 격자 자유 셀 중심만 잇는다. 그래서 표본이 물리 점유 셀에서 0.283 m 이상 떨어진다.
  - 따라서 `bottleneck_w` ≥ 1.82 > 1.364이고, 규칙은 성공한 팽창 A* 단위를 **전부 "도달"로 예측한다**.
    이는 코드와 기하로 확인한 사실이다(조향 점검).
  - 동결 기준도 처음 보는 이름이라 팽창 A*를 "도달"로 예측한다. 두 예측이 같아서 팽창 A*는 개선폭을 가를 수 없다.
  - 그래서 팽창 A*는 (b)에서 규칙의 도달 예측 정밀도로만 판정한다.

## 두 단계 실행

실행 명령은 아래와 같고, 출력 경로는 이것으로 고정한다. predict와 drive는 각각 한 번만 실행한다.

```powershell
# 사전 등록 최종 커밋(독립 검토 "실행 가능" 기록을 담은 커밋) = 실행 시점 HEAD
.venv/Scripts/python.exe results/failure_rule_holdout.py predict `
  --output-dir results/raw/failure_rule_holdout_20261202 --prereg-commit <사전 등록 최종 커밋>
# 출력을 results/analysis/failure_rule_holdout_20261202/predict/ 로 복사 → 전체 pytest → 예측 커밋
.venv/Scripts/python.exe results/failure_rule_holdout.py drive `
  --output-dir results/raw/failure_rule_holdout_20261202 --prereg-commit <사전 등록 최종 커밋> `
  --predictions-commit <예측 커밋>
```

- `--prereg-commit`은 predict 실행 시점의 HEAD로 한다. 그래서 실행된 코드가 사전 등록 코드와 같다.
- 예측 커밋에는 출력 복사본만 더한다. 예측 커밋과 drive 사이에는 코드를 바꾸지 않고 checkout도 하지 않는다.
- drive는 predict 시점 source hash와 대조한다.

### `predict` (주행 없음)

1. 깨끗한 트리와 사전 등록 커밋을 확인하고, 규칙과 기준 hash를 확인한다. 커밋된 예측 폴더가 이미 있으면 거부한다(predict는 한 번).
2. 신규 지도 풀을 만들고 입력 파일을 쓴다.
3. 각 query에서 네 planner를 물리 지도로 한 번씩 계획하고 `paths/<case>.json`에 기록한다(상태, 자세, 비용, metadata).
   - query마다 planner 인스턴스를 새로 만들고, `experiment`와 같은 `plan_once`로 부른다.
   - custom planner(팽창 A*, smoothed)의 예외나 계약 위반은 `planning_error` 기록이 된다.
4. 성공한 경로마다 8개 특징, 규칙 예측, 기준 예측, A* 경로와의 동일성을 계산한다.
   - 동일성은 같은 query의 raw A* 경로와 (x, y)가 점마다 같은지로 본다.
5. query마다 planner와 무관한 서술 지표 `query_maximin_w`를 계산한다.
   - 정의: 2 × (시작 셀에서 목표 셀까지 8-연결 자유 셀 경로들 가운데, 셀 중심 여유의 최솟값이 가장 큰 경로의 그 최솟값) / W.
6. 출력: `predictions.csv`, `queries.csv`, `novelty.json`, `protocol_predict.json`, `run_start.json`, `paths/`.
   - `protocol_predict.json`에는 입력·경로·source hash, 판정 규칙, 사전 등록 커밋이 들어 있다.
7. 이 출력(`inputs/` 제외)을 `results/analysis/failure_rule_holdout_20261202/predict/`에 복사하고, 전체 pytest 뒤
   **예측 커밋**을 만든다. 주행 결과는 이 커밋 전에 존재하지 않는다.

### `drive`

1. 깨끗한 트리를 확인한다. 예측 커밋이 HEAD의 조상이고, 사전 등록 커밋이 예측 커밋의 조상이어야 한다.
2. 커밋된 예측 폴더를 확인한다. 각 파일이 예측 커밋에 추적돼 있어야 하고(`git cat-file -e`), 그 뒤로 바뀌지 않아야 한다(`git diff --quiet`).
3. raw 예측 파일이 커밋된 사본과 바이트 단위로 같아야 하고, 다음도 모두 예측 단계와 같아야 한다. 하나라도 다르면 거부한다.
   - 경로 파일
   - raw `inputs/` 파일 hash
   - source hash, 판정 규칙, 사전 등록 커밋
   - `predictions.csv` 재계산: 커밋된 경로와 입력에 고정 규칙·기준을 다시 적용한 결과가 파일과 같아야 한다(계획 없음)
4. 각 query를 `experiment`로 주행한다.
   - A*는 다시 계획한다(결정적이다).
   - 나머지 셋은 `results/replay_planner.py`로 기록된 경로를 그대로 재생한다.
   - 주행한 경로·planning 상태가 기록과 다르거나, 주행 manifest의 팽창 반경이 0이 아니면 중단한다.
5. 라벨: 3 seed 중 2 이상 `reached`이면 도달.
6. 출력: `episodes.csv`, `labelled.csv`, `protocol_drive.json`(uv.lock, Python·OS, source hash, 판정 규칙, 두 커밋), `decision.json`.
   예외가 나면 `aborted.json`. 이미 주행한 출력은 다시 주행하지 않는다.

## 판정 (결과를 보기 전에 고정)

**1차 집합**은 경로가 있는 query×planner 중 경로가 같은 query의 raw A* 경로와 같지 않은 단위다. A* 자신과
후처리 fallback은 스텝 ①에서 자명하게 미도달이던 몫이라 서술로만 보고한다.
**본 planner 1차 집합**은 그중 `hybrid_astar`, `smoothed_low_clearance` 단위다.

### (a) 판정

| 조건 | 판정 |
|---|---|
| 본 planner 1차 집합에서 어느 클래스든 8 단위 미만 | `undecidable` |
| 아래 세 조건을 모두 충족 | `supported` |
| 그 밖 | `not_supported` (미충족 조건은 `unmet_conditions`) |
| 실행 중 예외, 경로·상태·입력 불일치 | `aborted` |

세 조건은 모두 본 planner 1차 집합에서 계산한다.

1. 규칙 BA ≥ 0.70 (허용오차 1e-9).
2. 지도 단위 cluster bootstrap으로 2000회 다시 뽑았을 때 규칙 BA의 2.5 백분위 > 0.50.
   - seed 20261202, 엄격한 부등호이고 허용오차는 없다.
   - 한 클래스만 남은 재표본은 빼고 그 수를 기록한다.
3. 규칙 BA − 동결 기준 BA ≥ 0.10 (허용오차 1e-9).

1차 집합 전체(팽창 A* 포함)의 규칙 BA는 서술로만 기록한다.

### (b) 처음 보는 planner

| 조건 | 판정 |
|---|---|
| 팽창 A* 1차 단위 중 규칙이 "도달"로 예측한 단위가 8개 미만 | `untested` |
| 그 예측의 정밀도(실제 도달 비율) ≥ 0.80 (허용오차 1e-9) | `confirmed` |
| 그 밖 | `refuted` |

### 해석 (미리 고정한 문장)

| (a) | (b) | 해석 |
|---|---|---|
| `supported` | `confirmed` | 규칙이 본 planner에서 planner 이름보다 낫고, 도달 예측이 처음 보는 planner에서도 맞는다 |
| `supported` | `refuted` | 본 planner에서만 지지된다. 처음 보는 planner에서는 임계 이상의 경로 여유가 도달을 보장하지 않는다 |
| `supported` | `untested` | 본 planner에서 지지된다. 처음 보는 planner로의 일반화는 시험되지 않았다 |
| `not_supported` | 무관 | 규칙이 본 planner에서 planner 이름보다 0.10 이상 낫지 않거나, held-out BA가 낮다. planner 이름에는 각 planner의 검증 gate와 fallback이 이미 들어 있다. (b)는 서술로만 쓴다 |
| `undecidable` | 무관 | 본 planner 1차 단위의 한 클래스가 너무 적다. (b)는 서술로만 쓴다 |

- 임계값·집합·기준은 결과를 본 뒤 바꾸지 않는다. 같은 seed로 재실행하지 않는다.

| (a) 판정 | 후속 |
|---|---|
| `supported` | 다음(planner 쪽 gate 후보 또는 정리)은 새 조향 점검과 사용자 승인 |
| `not_supported` | 음성 기록. 조향 권고대로 기능·GUI 트랙 복귀(사용자 결정 우선) |
| `undecidable`, `aborted` | 기록만, 이 seed로 재실행 없음 |

## 서술 지표 (판정에 쓰지 않음)

- 전체 단위, A*와 같은 단위, planner별로 다음 값을 낸다: 단위 수, 도달 수, 도달 예측 수, 정답 수, 도달 예측
  정밀도, BA(두 클래스가 있을 때만).
- 1차 집합에서 `bottleneck_w` 1.25–1.50 띠의 단위 성적.
- planning 실패 제외 수(planner별).
- `query_maximin_w` 구간(<1.0, 1.0–1.5, 1.5–2.0, ≥2.0)별 query 수와 어느 planner든 도달한 query 수.
- 충돌 시점(`start` 3 s 이내, `goal_approach` 목표 1 m 이내, `middle`)별 개수.

## 조향 권고와의 차이 (결과 보기 전)

| 항목 | 권고 | 이 등록 | 이유 |
|---|---|---|---|
| 주행 방식 | 예측 사전 커밋 | 예측 단계의 경로를 replay로 그대로 주행. A*만 다시 계획해 일치 확인 | Hybrid의 벽시계 timeout 때문에 다시 계획하면 경로가 달라질 수 있다. replay하면 예측한 경로를 정확히 주행한다 |
| 기준 모형 | 동결한 planner 이름 기준 | 스텝 ① 전체 단위로 맞춘 기준을 동결. 처음 보는 이름은 도달 | 규칙도 전체로 맞췄다. 처음 보는 이름 = 도달은 스텝 ① 등록 규칙이다 |
| 팽창 A* | 도달 예측 정밀도로 등록 | (b)로 분리해 정밀도 0.80에 판정을 둔다. (a)의 세 조건은 모두 본 planner로만 계산 | 팽창 A*는 반경 선택에서 이미 "도달" 예측으로 정해진다. 그래서 개선폭(착수 전 점검 P1)과 BA·bootstrap(독립 검토 P1)을 모두 희석하거나 뒤집는다. BA·bootstrap을 "1차 전체"로 계산하라는 조향 권고에서 벗어난 부분이다 |
| query 난이도 | 선택, 서술 | `query_maximin_w` 서술 | 권고 그대로 |
| 경로 파일 | hash 기록 | hash와 함께 파일도 예측 커밋에 포함 | Hybrid 경로의 재현을 보장할 수 없다 |

## 착수 전 점검 반영

| 지적 | 반영 |
|---|---|
| P1 팽창 A*에서 규칙과 기준의 예측이 같아 질문 (b)가 시험되지 않고 개선폭이 희석됨 | 질문을 (a)·(b)로 나누고, 개선폭을 본 planner로만 계산. (b)는 정밀도 기준. 해석 문장 고정 |
| P2-1 커밋된 사본 확인 없음 | `git cat-file -e`와 `git diff --quiet`로 예측 커밋 추적·불변 확인 |
| P2-2 drive가 입력·source·규칙을 재확인하지 않음, protocol 필드 부족 | 입력·source hash·판정 규칙·사전 등록 커밋 대조. `protocol_drive.json`에 필수 필드 기록 |
| P2-3 권고와의 차이 절 없음 | 위 표 |
| P2-4 테스트 누락 | 경로·입력 변조, 커밋 사본 변조, 조상 관계, 실패 replay, 주행 팽창 0, predict 재실행 거부 테스트 추가 |
| P2-5 `not_supported` 해석 미고정 | 해석 표 |
| P3 반경 근거 표현, 경로 파일 커밋, bootstrap 허용오차, 기록 불일치 | 반경 [0.283, 0.4) 명시, `paths/` 커밋, 엄격한 부등호 명시, ROADMAP·STEERING·HANDOFF 갱신 |

## 한계

- 같은 생성기 family(세 종류) 안의 held-out이다. 다른 지도 분포로 일반화되는지는 답하지 않는다.
- 팽창 A* 경로가 raw A* 경로와 같으면, 다시 말해 A*가 이미 장애물을 충분히 비켜 간 경우에는 1차 집합에서 빠진다.
  따라서 (b) 정밀도에도 들어가지 않는다. `same_as_astar_units`에는 planner별 분리가 없다.
- (a)가 `supported`가 아니면 `decision.json`의 `unseen_planner.verdict`(confirmed/refuted/untested)는 서술값이다.
  해석 표에 따라 판정에 쓰지 않는다.
- 규칙 임계는 민감하다. 스텝 ①에서 경계 근처 단위가 약 3 mm 여유 폭 안에 몰려 있었다.
- `bottleneck_w`는 경로 국소 여유이지 통로 폭이나 환경 난이도가 아니다. `query_maximin_w`는 서술 지표로만 쓴다.
- 기준 모형은 planner 이름만 본다. smoothed fallback 단위는 1차 집합에서 빠지므로, 기준은 스텝 ①보다 강해진다.
  smoothed 비-fallback 단위는 기준이 "도달"로, Hybrid는 "미도달"로 예측한다.
- 규칙·기준 hash는 이 작업 트리의 파일 바이트 기준이다. git 줄끝 변환(CRLF)으로 다시 체크아웃하면 hash가 달라질 수 있다.
- 스텝 ① 3차 검토가 남긴 한계(0.05 m 미만 왕복 경로의 footprint 방향)는 그대로 둔다. 특징 코드를 수정하지 않기 때문이다.
- 관련 선행: [arXiv:2611.06453](https://arxiv.org/abs/2611.06453)은 통로 폭 같은 측정 축 위에서 agent별 실패 경계를
  추정한다. 다만 planner를 분리하지 않고, 고정 규칙을 미사용 지도에서 검증하지도 않는다. 이 문헌은 점검자가 찾았고 초록만 확인했다.

## 독립 검토

독립 검토자는 원래 `openai-codex/gpt-6.2-astra`로 정했다. 그러나 사용량 한도(`usage_limit_reached`)와 Gemini 무료
할당량 소진으로 쓸 수 없어서 `anthropic/claude-opus-5-5`로 받았다. 조향 점검자(Fable)와는 다른 모델이다.

1차 검토(`ae48dc2` 대상): 판정 "수정 후 재검토". 원문은 `pipeline-logs/raceplan/runs/holdout_prereg_review_20261202/out.md`다.

| 지적 | 반영 |
|---|---|
| P1 BA·bootstrap에 팽창 A*가 섞여 (a)를 오염 | 세 조건 모두 본 planner 1차 집합으로 계산. 팽창 A*를 넣어도 BA·bootstrap·판정이 그대로인지 테스트 |
| P2 predict가 `plan_once`를 쓰지 않음 | `plan_once(is_custom)`로 계획. query마다 planner 인스턴스를 새로 만듦 |
| P2 무결성 분기 테스트 부족 | 임시 git 저장소로 "커밋 뒤 변경" 거부 테스트. 판정 규칙·source 불일치 거부 테스트 |
| P3 primary·팽창 A* 주장 테스트 없음 | fallback(=A* 경로) primary 제외, 팽창 A* `bottleneck_w` ≥ 1.82·도달 예측 테스트 |
| P3 drive가 예측을 재계산하지 않음 | 커밋된 경로·입력으로 `predictions.csv` 재계산 대조(일관되게 바꾼 예측도 거부) |
| P3 predict 재실행·줄끝·인스턴스 재사용 | `run_start.json`을 예측 커밋에 포함. 예측 커밋과 drive 사이에 checkout하지 않는다. 인스턴스는 query마다 새로 만든다 |

2차 검토(같은 모델, `e8dafc3` 대상): 판정 **실행 가능**. 원문은 `out2.md`이고, 1차 지적이 모두 해결됐다고
확인받았다. 실행 코드는 바꾸지 않고, 남은 지적은 문서와 절차로만 반영한다.

| 지적 | 반영 |
|---|---|
| P2 사전 등록 커밋 미고정, source와 사전 등록 커밋 대조 없음 | 실행 명령과 "`--prereg-commit` = predict 시점 HEAD" 규칙을 위에 고정. 검토 뒤 커밋은 문서만 바꾼다 |
| P3 custom 예외 → `planning_error` → replay 경로의 테스트 없음 | 기록만 한다. `plan_once`·replay 상태 일치는 `check_driven`이 실제 실행에서 확인하고, 불일치면 `aborted` |
| P3 (a)가 지지가 아닐 때 (b) 필드 오독 | 한계 절에 "서술값"으로 명시 |
| P3 A*와 같은 팽창 A* 경로가 (b)에서 빠짐 | 한계 절에 명시 |
| P3 predict·drive 1회가 절차로만 보장 | 출력 경로 고정. 실행 기록은 HANDOFF에 남긴다 |

## 결과 (2026-12-02, predict 1회 · drive 1회)

| 단계 | 커밋 | 내용 |
|---|---|---|
| predict | 사전 등록 `ddb2c5d`(실행 HEAD) | seed 2108–2185를 훑어 신규 지도 24개(근사·완전 중복 26개는 건너뜀). query 47개(`2112/q0`은 생성 불가). 약 2분 |
| 예측 커밋 | `134c97f` | `predict/`(경로 47개 포함). 전체 pytest 273 passed + 부하 의존 audit 간헐 실패 1건(단독 재실행 통과) |
| drive | 실행 HEAD `134c97f` | episode 564개, 약 100 s. 경로·상태·입력·예측 재계산 검사를 모두 통과했고 `aborted` 없음 |

### 판정

| 항목 | 값 |
|---|---|
| 본 planner 1차 단위 | 79 (Hybrid A* 45, smoothed 34). 도달 46 / 미도달 33 |
| **규칙 BA** | **0.967** |
| 동결 기준 BA | 0.765 |
| **개선폭** | **+0.202** (≥ 0.10) |
| bootstrap BA 2.5 백분위 | 0.925 (> 0.50, 버린 재표본 0) |
| **(a) 판정** | **`supported`** (미충족 조건 없음) |
| 팽창 A* 1차 단위 / 도달 예측 / 실제 도달 | 42 / 42 / 41 |
| (b) 정밀도 | 0.976 (≥ 0.80) → **`confirmed`** |

사전 고정 해석은 다음과 같다. "규칙이 본 planner에서 planner 이름보다 낫고, 도달 예측이 처음 보는 planner에서도 맞는다."

본 planner 1차 단위의 오류는 다음과 같다(`drive/labelled.csv`).

| planner | 실제 | 규칙 예측 | 기준 예측 | 단위 |
|---|---|---|---|---:|
| hybrid_astar | 미도달 | 미도달 | 미도달 | 29 |
| hybrid_astar | 도달 | 도달 | 미도달 | 13 |
| hybrid_astar | 도달 | 미도달 | 미도달 | 3 |
| smoothed_low_clearance | 도달 | 도달 | 도달 | 30 |
| smoothed_low_clearance | 미도달 | 미도달 | 도달 | 4 |

- 규칙은 3번 틀렸다. Hybrid A* 도달 3건을 미도달로 예측한 것이고, 도달 예측 43건은 모두 맞았다.
- 기준은 20번 틀렸다. Hybrid 도달 16건과 smoothed 미도달 4건이다.

### 서술 (판정에 쓰지 않음)

| planner | 단위 | 도달 | 규칙 정답 | 도달 예측 정밀도 |
|---|---:|---:|---:|---:|
| astar | 47 | 10 | 44 | 1.00 (7/7) |
| **astar_inflated** | 47 | **46** | 46 | 0.98 (46/47) |
| hybrid_astar | 45 | 16 | 42 | 1.00 (13/13) |
| smoothed_low_clearance | 47 | 30 | 47 | 1.00 (30/30) |

- 전체 186 단위에서 규칙 BA는 0.965이고, 도달 예측 97건 중 96건이 맞았다.
- A*와 같은 경로(65 단위)에서 BA는 0.90이다. A* 경로 중 `bottleneck_w`가 높은 7건은 모두 도달했다.
- `bottleneck_w` 1.25–1.50 띠의 1차 단위는 15개이고, 그중 13개를 맞혔다.
- 팽창 A*의 유일한 미도달(`seed2130_offset_islands__q1`)은 `bottleneck_w` 1.935인 경로다.
- planning 실패는 Hybrid A* timeout 2건(제외)이다.
- `query_maximin_w`는 47 query 중 45개가 ≥ 2.0, 2개가 1.5–2.0이다. 구간이 거의 갈리지 않아 query 난이도
  서술로는 정보가 적다.
- 충돌 시점: A*는 start 31·middle 80, Hybrid는 18·69, smoothed는 19·32, 팽창 A*는 start 3이다. goal_approach는 0건이다.

### 해석과 한계

- 고정 규칙(경로 국소 여유 지름 ≤ 1.36 W이면 미도달)은 처음 보는 지도에서도 본 planner의 폐루프 도달을 planner
  이름보다 크게 잘 예측했다. 처음 보는 planner(팽창 A*)에서도 도달 예측이 맞았다.
- **팽창 A*가 46/47 query에서 도달했다.** Hybrid A* 16/45, smoothed 30/47, raw A* 10/47보다 훨씬 높다.
  - 이것은 판정 대상이 아닌 서술이다. 그러나 11월 연구들이 팽창 없는 A*를 기준으로 쓴 것이 약한 기준이었다는
    첫 조향 점검의 지적을 강하게 뒷받침한다.
  - 다만 "차폭/2 여유"만으로는 부족하다. Hybrid A* 45 단위 중 44개가 중심선 여유 ≥ W/2(`bottleneck_w` ≥ 1.0)였는데,
    그중 29개가 미도달이었다(미도달 최댓값 1.338). 임계 1.364는 여유 0.211 m(W/2 + 약 0.056 m)이고,
    팽창 A* 경로의 여유는 0.30 m다. 그러므로 결정적인 것은 "W/2에 추종 오차 여유를 더한 값"이다.
  - 팽창 반경은 규칙 임계를 알고 골랐고, 팽창 A*의 도달률 자체는 사전 등록한 질문이 아니다.
  - raw A* 경로의 `bottleneck_w`는 0.645(여유 0.10 m)로 W/2보다 작아 차체가 기하적으로 겹친다. 11월의 "A* 대비"
    개선·구제 수치는 이런 기준 대비 값이라 다시 서술해야 한다.
- (b) `confirmed`의 범위: 팽창 A* 1차 42 단위 중 39개가 `bottleneck_w` = 1.935 한 값이고, "미도달" 예측은 0건이다.
  그래서 (b)는 "여유 0.3 m 경로는 도달한다"만 시험했다. 임계 근처나 처음 보는 planner의 미도달 쪽은 시험하지 않았다.
- 유효 표본은 79보다 작다.
  - 서로 다른 지도에서 A*·팽창 A*·Hybrid 특징이 완전히 같은 query가 있다(seed2109 q1과 seed2124 q1).
  - smoothed 미도달 4건은 `bottleneck_w` 1.141–1.146, 출발 여유 0.068–0.070으로 사실상 같은 상황의 복제다.
  - 신규성은 지도·query hash와 IoU만 본다. 그래서 지도 단위 bootstrap 하한 0.925는 낙관적일 수 있다.
  - 다음 등록에서는 A* 경로 hash가 같은 query를 한 cluster로 묶는다.
- 같은 생성기 family(세 종류) 안의 결과다. 다른 지도 분포, 다른 차량·추종기 설정으로의 일반화는 시험하지 않았다.
- `bottleneck_w`는 경로 수준 지표다. 환경 난이도 지표인 `query_maximin_w`는 47 query 모두 1.94 이상이었다.
  이 생성기에는 환경이 좁아서 어려운 query가 없고, 실패는 모두 planner 경로가 장애물에 붙어서 생겼다.
  따라서 차별점 3(환경 난이도)은 이 결과로 진전되지 않았다.
- 사후 서술(판정과 무관): 저곡률 예외 가지를 빼고 한 줄 규칙만 쓰면 본 planner BA는 약 0.924다(점검자 계산).

### 다음 (사용자 결정 필요)

후속은 사전 고정대로 새 조향 점검과 사용자 승인을 거친다. 후보는 다음과 같다.

1. planner 쪽 gate(스텝 ③): 경로 국소 여유가 임계 아래면 거부하고, 팽창 A* 같은 대안으로 대체한다.
2. 결과 정리(논문·보고서): 고정 controller에서의 경로 여유 규칙과 미사용 지도 검증이 중심이다.
3. 기능·GUI 트랙 복귀: 팽창 A*를 기본 planner 후보로 노출하는 방안을 함께 검토한다.
