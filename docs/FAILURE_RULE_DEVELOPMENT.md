# 주행 전 기하량 실패 규칙 개발 (조향 스텝 ①, 사전 등록)

상태: **사전 등록**. 결과 없음. 이 문서·runner·테스트를 커밋한 뒤 독립 검토를 받고, 깨끗한 트리에서 한 번만 실행한다.

## 배경과 승인

- 2026-12-02 첫 조향 점검(`docs/STEERING.md`)의 판정은 **조정**이다. 권고는 후보 planner 개발을 멈추고
  "주행 전 경로 기하량으로 폐루프 도달을 설명하는 규칙"을 먼저 만드는 것이다.
- 사용자는 2026-12-02 폼에서 "권고대로"를 골랐고, 같은 날 "ㅇㅇ 스텝 1 진행해줘"로 착수를 요청했다.
- 이 스텝은 차별점 3(차량 기준 난이도 정규화)과 4(실패 계층화)를 다룬다. controller와 planner는 바꾸지 않는다.
- 착수 전 조향 점검(2026-12-02, `fable-steward`) 판정은 **유지(조건부)**다. 지적된 P1 1건과 P2 6건은 이 문서와
  runner에 반영했다(아래 "착수 전 점검 반영").

## 질문

주행 전에 계산할 수 있는 차량 정규화 경로 기하량이 query×planner 단위의 도달 여부를 planner 이름보다 잘
예측하는가.

## 입력 (모두 노출됨, 새 주행 없음)

| 출처 | query | planner | 주행 seed |
|---|---|---|---|
| `results/raw/leadin_rescue_development_20261124` | 20 | astar, hybrid_astar, smoothed_low_clearance, leadin_rescue_k3, leadin_rescue_k6, leadin_straight | 11–13 |
| `results/raw/margin_rescue_development_20261125` | 24 | astar, hybrid_astar, smoothed_low_clearance, leadin_rescue_k3, margin_rescue_08, margin_rescue_11 | 11–13 |
| `results/raw/leadin_holdout_20261125` | 24 | astar, hybrid_astar, smoothed_low_clearance, leadin_rescue_k3 | 41–43 |

- `results/raw`는 git에서 제외된다. 그래서 runner가 읽는 파일의 sha256을 모두 `protocol.json`의
  `input_sha256`에 남긴다. 대상은 episodes, manifest, 경로 CSV, 지도 yaml·pgm이다.
- 지도 yaml·pgm의 sha256은 manifest의 `map_yaml_sha256`·`map_image_sha256`과 대조하고, 다르면 중단한다.
- 총괄은 이 결과들의 요약(도달 수, 구제 경로 여유, 충돌 query)을 이미 보았다. 그러므로 이 스텝은 개발이고,
  규칙이 맞는지는 스텝 ②(새 지도 held-out)에서만 판단한다.

## 단위와 라벨

- 단위: 저장 경로가 있는 query×planner 하나. 경로 좌표가 다른 planner와 같아도 합치지 않는다. 예를 들어
  구제가 거부되면 후처리 경로가 A* 경로와 같아진다.
- 같은 경로를 공유하는 단위 묶음의 수와, 그 안에서 라벨이 갈린 묶음은 `identical_paths`에 서술로만 남긴다.
- 경로가 없는 (query, planner), 즉 planning 실패는 제외하고 planner별 개수를 `excluded_planning_failures`에 남긴다.
  이 규칙은 경로가 주어진 뒤의 폐루프 실패만 다룬다.
- (query, planner)마다 episode가 정확히 3개가 아니거나, episode 없는 저장 경로가 있으면 중단한다.
- 라벨: 3 seed 중 2 이상 `reached`이면 도달.

## 특징 (8개, 사전 고정)

L = 추종기 lookahead 0.8 m, W = 차폭, κ_max = tan(0.45)/0.33. footprint 여유는 경로를 0.05 m로 재표본화하고
접선 방향으로 차체를 놓아 `Clearance.footprint`로 잰다.

| 이름 | 정의 |
|---|---|
| `min_clearance_w` | 경로 전체 최소 footprint 여유 / W |
| `start_clearance_w` | 경로 앞 2L 구간의 최소 footprint 여유 / W |
| `curvature_ratio` | 0.1 m 재표본 이산 곡률 최대값 / κ_max |
| `start_offset_ld` | 시작 자세와 경로 첫 점의 거리 / L |
| `heading_mismatch_rad` | 시작 yaw와 경로 첫 0.3 m 방향의 차 |
| `first_corner_ld` | 각 꼭짓점에서 뒤쪽 0.5 m 창 안의 절대 회전량 합이 30°에 처음 닿는 호 길이 / L. 없으면 경로 길이 / L |
| `bottleneck_w` | 2 × 경로 위 최소 점 여유 / W |
| `detour` | 경로 길이 / 시작–경로 끝 직선 거리 |

## 규칙 학습과 비교

- 모형: 클래스 균형 가중 Gini의 결정 트리. 깊이 2 이하(분기 3개, 특징 3개 이하), 잎 최소 5 단위.
- 기준(baseline): planner 이름만 쓴다. 학습 지도에서 그 planner의 도달률이 0.5 이상이면 도달로 예측하고,
  처음 보는 이름은 학습 전체 다수로 예측한다.
- 평가: 지도 단위 leave-one-map-out(지도 = `map_image_sha256`). 같은 지도의 모든 query와 planner는 함께
  빠진다. 같은 경로를 공유하는 단위도 같은 query라서 같은 fold에 들어간다.
- 지표: 트리와 기준 모두 balanced accuracy(BA).
- 고정 규칙: `selected`일 때 `rule.json`으로 고정하는 것은 전체 단위로 다시 맞춘 트리다. LOMO 각 fold의
  트리와는 다를 수 있다.

## 판정 (결과를 보기 전에 고정)

| 조건 | 판정 | 후속 |
|---|---|---|
| 어느 클래스든 8 단위 미만 | `undecidable` | 기록만, 이 스텝에서 재실행 없음 |
| 트리 BA ≥ 0.75이고 트리 BA − 기준 BA ≥ 0.10 (두 비교 모두 허용오차 1e-9) | `selected` | `rule.json` 고정. 스텝 ②는 별도 사전 등록·검토·사용자 승인 |
| 그 밖 | `none` | 음성 기록. 조향 권고대로 기능·GUI 트랙 복귀(사용자 결정 우선) |
| 실행 중 예외 | `aborted` | 기록만, 이 스텝에서 재실행 없음 |

- 임계값은 결과를 본 뒤 바꾸지 않는다. 특징을 더하거나 빼는 것, 깊이를 바꾸는 것, 같은 68 query로 다시
  시도하는 것은 모두 새 스텝이고, 이번 판정을 대신하지 않는다.
- `none`은 "이 8개 기하량의 깊이 2 트리가 planner 이름보다 0.10 이상 낫지 않다"는 뜻으로만 해석한다. planner
  이름에는 각 planner의 검증 gate와 fallback 동작이 이미 들어 있다.
- 결과 보고에는 최종 트리 구조와 LOMO 예측표(`features.csv`)를 그대로 싣는다. 어떤 특징이 쓰였는지는
  서술일 뿐, 별도 선택 근거로 쓰지 않는다.

## 서술 지표 (판정에 쓰지 않음)

- **planner별 LOMO BA**: 같은 LOMO 예측표에서 planner 단위로 트리와 기준의 BA를 계산한다(재적합 없음,
  `per_planner`). 한 planner 안에서 클래스가 하나뿐이면 null이다. 일부 특징(시작 오프셋, 곡률)이 planner를
  구분하는 지문 역할을 할 수 있어서, 트리 이득이 planner 안의 분리에서 오는지 보기 위한 것이다.
- **충돌 시점**: `driving_collision` episode만 센다(`initial_collision` 제외). 모든 단위의 episode가 대상이다.
  3 s 이내면 `start`, 목표 1 m 이내면 `goal_approach`, 나머지는 `middle`로 나누고 planner별 개수를
  `collision_phase_counts`에 남긴다.

## 조향 권고와의 차이 (결과 보기 전 변경)

| 항목 | 권고 | 이 등록 | 이유 |
|---|---|---|---|
| 특징 수 | 7 | 8 (`heading_mismatch_rad` 추가) | 시작 자세 정렬은 출발 직후 충돌과 직접 관련된다 |
| 단위 | query×planner | 같음. 경로 중복은 합치지 않는다 | 합치면 대표 planner 순서가 기준 모형과 라벨을 바꾼다 |
| planning 실패 | 명시 없음 | 제외하고 개수만 기록 | 주행 전 경로 기하량이 정의되지 않는다 |
| 경계 비교 | 명시 없음 | 허용오차 1e-9 | 0.85 − 0.75가 부동소수에서 0.1보다 작다 |

## 착수 전 점검 반영

| 지적 | 반영 |
|---|---|
| P1-1 지도 입력 무해시 | 지도 yaml·pgm sha256을 manifest와 대조하고 `input_sha256`에 기록 |
| P2-1 중복 제거가 기준 의미를 바꿈 | 중복 제거를 없애고 query×planner 단위로 통일. `none` 해석을 위에 한정 |
| P2-2 planner 지문 | planner별 LOMO BA를 서술 지표로 사전 등록 |
| P2-3 권고와 다른 점, 제외 건수 | "조향 권고와의 차이" 절. 제외 개수 기록, episode 3개 검사 |
| P2-4 부동소수 경계 | 허용오차와 경계 테스트 |
| P2-5 `run()` 종단 테스트 없음 | 합성 source로 `run()` 종단 테스트 추가 |
| P2-6 기록 | 착수 문구를 HANDOFF에 기록. 독립 검토는 다른 모델(`openai-codex/gpt-6.2-astra`)로 받음 |

## 독립 검토

사전 등록 커밋 뒤 `openai-codex/gpt-6.2-astra`로 받는다. 지적과 반영은 이 절에 추가한다.

## 실행

```powershell
.venv/Scripts/python.exe results/failure_rule_development.py `
  --output-dir results/raw/failure_rule_development_20261202 --prereg-commit <사전 등록 커밋>
```

- runner는 추적 파일이 수정된 트리와, 사전 등록 커밋이 HEAD의 조상이 아닌 경우를 거부한다.
- 출력: `protocol_start.json`, `features.csv`, `rule.json`, `protocol.json`, `decision.json`. 예외가 나면 `aborted.json`.
- 결과 커밋 전에 출력을 `results/analysis/failure_rule_development_20261202/`로 복사하고 전체 pytest를 다시 돌린다.

## 한계

- 단위 수가 작고(최대 약 360), A* 단위는 팽창 없는 점-grid 경로라 쉽게 실패한다. 그래서 planner 이름 기준이
  강할 수 있고, 그 경우 `none`이 정상적인 결과다.
- 같은 경로를 공유하는 단위가 있어 독립 관측 수는 단위 수보다 적다. LOMO는 지도 단위라 누출은 없다.
- 같은 지도 생성기 family 안의 자료다. 다른 family로 일반화되는지는 이 스텝이 답하지 않는다.
- 개발 결과이므로 `selected`여도 "규칙이 실패를 설명한다"는 주장은 스텝 ② 전에는 하지 않는다.
