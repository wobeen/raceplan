# 주행 전 기하량 실패 규칙 개발 (조향 스텝 ①)

상태: **완료, 판정 `selected`**(2026-12-02 1회 실행). 사전 등록 `018aa8c`, 실행 커밋 `1e324ec`.
결과는 `results/analysis/failure_rule_development_20261202/`에 있다. 아래 "결과" 절 위의 내용은 실행 전에 고정한 그대로다.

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
- 지도는 batch마다 한 번 로드한다. 로더가 실제로 읽은 yaml과 이미지(`MapMetadata.yaml_path`·`image_path`)의
  sha256을 manifest의 `map_yaml_sha256`·`map_image_sha256`과 대조하고, 다르면 중단한다. 특징 계산에는 그
  로드 결과의 grid를 그대로 쓴다.
- 총괄은 이 결과들의 요약(도달 수, 구제 경로 여유, 충돌 query)을 이미 보았다. 그러므로 이 스텝은 개발이고,
  규칙이 맞는지는 스텝 ②(새 지도 held-out)에서만 판단한다.

## 단위와 라벨

- 단위: 저장 경로가 있는 query×planner 하나. 경로 좌표가 다른 planner와 같아도 합치지 않는다. 예를 들어
  구제가 거부되면 후처리 경로가 A* 경로와 같아진다.
- 같은 경로를 공유하는 단위 묶음의 수와, 그 안에서 라벨이 갈린 묶음은 `identical_paths`에 서술로만 남긴다.
- 경로가 없는 (query, planner), 즉 planning 실패는 제외하고 planner별 개수를 `excluded_planning_failures`에 남긴다.
  이 규칙은 경로가 주어진 뒤의 폐루프 실패만 다룬다.
- 입력 일관성 검사. 하나라도 어긋나면 제외하지 않고 중단한다.
  - 출처별 batch 수가 등록한 query 수(20, 24, 24)와 같고, batch 이름과 episodes의 case가 같다.
  - 등록 planner 집합(위 입력표)과 등록 seed(개발 11, 12, 13 / held-out 41, 42, 43)는 코드(`SOURCES`)에 고정한다.
    manifest의 `planners`·`simulation_seeds`를 먼저 등록값과 대조한다.
  - 그다음 episodes의 planner와 경로 CSV의 planner를 등록 planner와 대조한다.
  - 각 (query, planner)의 episode `simulation_seed`가 등록 seed와 정확히 한 번씩 맞는다.
  - `planning_status`가 모두 `success`인 경우에만 저장 경로가 있다. 그 반대도 성립해야 한다.
- 라벨: 3 seed 중 2 이상 `reached`이면 도달.

## 특징 (8개, 사전 고정)

L = 추종기 lookahead 0.8 m, W = 차폭, κ_max = tan(0.45)/0.33. 모든 거리는 저장 경로 꺾은선의 **호 길이**다.
`resample`의 n+1개 표본 중 i번째는 정확히 호 길이 i·(길이/n) 위치에 있다(간격은 길이/⌈길이/요청 간격⌉).
footprint 여유는 0.05 m 요청 간격으로 재표본화하고, 표본 사이 현의 방향으로 차체를 놓아 `Clearance.footprint`로 잰다.

| 이름 | 정의 |
|---|---|
| `min_clearance_w` | 경로 전체 최소 footprint 여유 / W |
| `start_clearance_w` | 호 길이 2L 이내 표본의 최소 footprint 여유 / W |
| `curvature_ratio` | 0.1 m 요청 간격 재표본에서 (이웃 현의 방향 변화 / 호 간격)의 최대값 / κ_max |
| `start_offset_ld` | 시작 자세와 경로 첫 점의 거리 / L |
| `heading_mismatch_rad` | 시작 yaw와, 경로 첫 점에서 호 길이 min(0.3 m, 경로 길이) 지점(보간)으로 가는 방향의 차 |
| `first_corner_ld` | 0.1 m 요청 간격 재표본의 각 내부점에서 뒤쪽 0.5 m 호 창 안의 절대 회전량 합이 30°에 처음 닿는 호 길이 / L. 없으면 경로 길이 / L |
| `bottleneck_w` | 2 × 경로 위 최소 점 여유 / W |
| `detour` | 경로 호 길이 / max(시작–경로 끝 직선 거리, 0.05 m) |

퇴화 경우의 규약은 다음과 같다.

- 길이 0인 정지 경로는 접선이 없다. footprint는 시작 yaw로 놓고, 곡률·heading 차·첫 코너는 0, detour는 1이다.
- 시작점으로 돌아오는 경로는 detour 분모가 0.05 m로 막혀 큰 값이 된다.
- 경로가 0.3 m 안에서 첫 점으로 되돌아와 heading 보간점이 첫 점과 같으면, 첫 비영 구간의 방향을 쓴다.
- 재표본 점이 3개 미만이면 곡률은 0, 첫 코너는 경로 길이다.

## 규칙 학습과 비교

- 모형: 클래스 균형 가중 Gini의 결정 트리. 깊이 2 이하(분기 3개, 특징 3개 이하), 잎 최소 5 단위.
  - 가중치는 루트 표본의 1/n_도달, 1/n_실패다.
  - 잎은 k_도달·n_실패 ≥ k_실패·n_도달이면 도달로 예측한다. 정수로 비교해서 동률이 부동소수 합산에 뒤집히지 않는다.
  - 분기는 이득이 1e-12를 넘을 때만 한다. 이득이 같으면 앞 특징·낮은 임계값을 쓴다.
- 기준(baseline, 판정용): planner 이름만 쓰고, 트리와 **같은 클래스 균형 가중**의 planner별 다수결을 낸다.
  - 학습 지도에서 그 planner의 도달률이 학습 전체 도달률 이상이면 도달로 예측한다(정수 비교, 동률은 도달).
  - 처음 보는 planner는 동률이므로 도달로 예측한다. 학습 fold에 클래스가 하나뿐이면 그 클래스로 예측한다.
- 보조 기준(서술 전용): 가중치 없는 planner별 다수결(도달률 0.5 이상). BA를
  `auxiliary_unweighted_baseline_balanced_accuracy`에 남긴다.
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
- `none`은 두 조건 중 하나 이상을 충족하지 못했다는 뜻이다. 조건은 절대 BA ≥ 0.75와, 기준보다 0.10 이상의
  개선이다. 어느 조건이 미충족인지는 `unmet_conditions`에 따로 남긴다.
- planner 이름에는 각 planner의 검증 gate와 fallback 동작이 이미 들어 있다. 그래서 개선폭 미충족은 "이 8개
  기하량의 깊이 2 트리가 그 조합보다 0.10 이상 낫지 않다"로만 해석한다.
- 단위가 0개여도 `undecidable`이다. 이때 BA는 null이고, `features.csv`에는 머리글만 쓴다.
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

1차 검토: `openai-codex/gpt-6.2-astra`, 사전 등록 커밋 `c019b7d` 대상, 판정 "수정 후 재검토". 원문은
`pipeline-logs/raceplan/runs/failrule_prereg_review_20261202/out.md`에 있다.

| 지적 | 반영 |
|---|---|
| P1 기준이 트리와 다른 목표(무가중 0.5) | 판정 기준을 같은 클래스 균형 가중의 planner별 다수결로 바꿈. 무가중 다수결은 보조 서술로 남김. 미관측·동률·단일 클래스 규칙 고정 |
| P1 `none` 해석이 판정식과 모순 | 해석을 "두 조건 중 하나 이상 미충족"으로 고치고 `unmet_conditions` 기록 |
| P1 seed·누락 검사 부족 | 등록 query 수, manifest planner, seed 정확 일치, planning 상태·경로 일치를 검사하고 불일치 시 중단 |
| P1 해시 검사한 이미지와 로드한 이미지가 다를 수 있음 | 로더가 읽은 파일의 해시를 대조하고 그 grid를 재사용 |
| P1 0.05 m가 아닌 실제 간격, 현의 합 | 모든 거리를 원경로 호 길이로 바꿈. heading은 호 길이 min(0.3, 길이) 지점을 보간 |
| P2 퇴화 경로 | 정지·회귀·짧은 경로 규약을 문서와 테스트로 고정 |
| P2 가중·동률 테스트 | 가중치에 따라 잎 예측이 갈리는 예, 수학적 동률(정수 비교), 이득 동률의 특징 순서 테스트 추가 |
| P2 빈 단위·중단 기록 | 빈 단위는 `undecidable`(BA null, 머리글만 있는 CSV). 수집 전에 `run_start.json`, `aborted.json`에 커밋 기록 |
| P3 노출 해석 | `selected`는 새 지도에서 검증할 규칙을 고른 것으로만 보고(한계 절) |

2차 검토(같은 모델, `e94be75` 대상): 판정 "수정 후 재검토". 원문은 같은 폴더의 `out2.md`에 있다.
1차 지적 중 기준 모형, `none` 해석, 입력 형식, 지도 검증, 빈 실행 기록은 해결됐다고 확인받았다.

| 지적 | 반영 |
|---|---|
| P1 planner·seed를 비추적 manifest에서만 가져옴 | 출처별 등록 planner·seed를 코드에 고정하고 manifest부터 대조. manifest와 episodes가 함께 틀린 경우와 planner가 함께 빠진 경우를 테스트 |
| P2 0.3 m 안에서 되돌아오는 경로의 heading | 첫 비영 구간 방향으로 대체. 정지 footprint yaw와 나누어떨어지지 않는 꺾은선 테스트 추가 |

3차 검토(같은 모델, `018aa8c` 대상): 판정 **실행 가능**. 원문은 `out3.md`다. P1은 없고, 기록만 남긴다.

- 첫 코너는 원경로 꼭짓점이 아니라 재표본 내부점에서 센다. 위 특징표에 명시했다.
- manifest seed는 순서까지 비교한다. 세 출처 모두 등록 순서로 기록돼 있어 거짓 중단은 예상하지 않는다.
- 한계: 0.05 m보다 짧은 왕복 경로에서는 footprint 표본 양 끝이 같아서 차체 방향이 `atan2(0, 0)` = 0이 된다.
  실제 발생 여부는 확인하지 않았고, 이번 동결본에서는 고치지 않는다. 다음 등록에서 0 길이 현의 방향을 명시한다.

## 실행

```powershell
.venv/Scripts/python.exe results/failure_rule_development.py `
  --output-dir results/raw/failure_rule_development_20261202 --prereg-commit <사전 등록 커밋>
```

- runner는 추적 파일이 수정된 트리와, 사전 등록 커밋이 HEAD의 조상이 아닌 경우를 거부한다.
- 출력: `run_start.json`, `protocol_start.json`, `features.csv`, `rule.json`, `protocol.json`, `decision.json`.
  예외가 나면 `aborted.json`.
- 결과 커밋 전에 출력을 `results/analysis/failure_rule_development_20261202/`로 복사하고 전체 pytest를 다시 돌린다.
- 기록: 1차 검토 반영 중 실제 입력에 대한 무결성 사전 점검(단위 수·특징 유한성만 출력)을 시작했다가 끝나기 전에
  취소했다. 출력은 보지 않았다. 내부에서 라벨을 읽는 실행이라 "실제 입력 수집은 등록된 1회 실행뿐"이라는
  규칙에 맞지 않기 때문이다. 이후 실제 입력은 등록된 실행에서만 읽는다.

## 한계

- 단위 수가 작고(최대 약 360), A* 단위는 팽창 없는 점-grid 경로라 쉽게 실패한다. 그래서 planner 이름 기준이
  강할 수 있고, 그 경우 `none`이 정상적인 결과다.
- 같은 경로를 공유하는 단위가 있어 독립 관측 수는 단위 수보다 적다. LOMO는 지도 단위라 누출은 없다.
- 같은 지도 생성기 family 안의 자료다. 다른 family로 일반화되는지는 이 스텝이 답하지 않는다.
- 개발 결과이므로 `selected`여도 "규칙이 실패를 설명한다"는 주장은 스텝 ② 전에는 하지 않는다.

## 결과 (2026-12-02, 1회 실행)

사전 등록 `018aa8c`, 실행 HEAD `1e324ec`, 깨끗한 트리에서 실행했다. 벽시계 시간은 약 40 s다.

| 항목 | 값 |
|---|---|
| 단위 / 지도 | 360 / 41 |
| 도달 / 미도달 | 152 / 208 |
| planning 실패 제외 | 0 |
| 같은 경로를 공유하는 묶음 / 그 안의 라벨 불일치 | 72 / 0 (서로 다른 경로 184개) |
| **LOMO 트리 BA** | **0.902** (도달 재현율 125/152, 미도달 재현율 204/208) |
| LOMO 기준 BA (균형 planner 다수결) | 0.645 |
| 개선폭 | +0.257 |
| 보조: 무가중 planner 다수결 BA | 0.626 |
| **판정** | **`selected`** (미충족 조건 없음) |

고정된 규칙(`rule.json`, 전체 360 단위로 적합)은 다음과 같다.

```text
bottleneck_w <= 1.364 ?
  예: curvature_ratio <= 0.616 ? 예 → 도달(5 단위) / 아니오 → 미도달(217 단위)
  아니오: start_clearance_w <= 0.255 ? 예 → 도달(8) / 아니오 → 도달(130)
```

- 오른쪽 가지의 두 잎은 모두 도달이라 사실상 쓰이지 않는다. 규칙을 요약하면 "경로 중심선의 최소 장애물·경계
  거리의 두 배가 차폭의 1.36배 이하이면, 곡률이 매우 낮지 않은 한 미도달"이다.
- `bottleneck_w` = 2 × (경로 표본점에서 가장 가까운 점유 셀·지도 경계까지 거리의 최소값) / 차폭이다.
  - 이 값은 경로의 국소 여유 지름이다. **통로 폭 관측값도, 환경 난이도도 아니다.** 한쪽 벽에만 붙어도
    작아지고, 같은 query에서도 planner마다 다르다. 차별점 3에 대해서는 "경로 수준의 차량 정규화 여유"까지만 말할 수 있다.
  - 임계 1.36은 경로 양옆 여유가 약 0.18 W(약 0.056 m)라는 뜻이다. 추종 RMSE(약 0.03–0.05 m)와 같은 크기다.
    이 환산은 점검자의 추정이다.
- 곡률 예외 잎(5 단위)은 서로 다른 경로 2개뿐이고, smoothed 계열 경로에서만 작동한다.
- 임계가 민감하다. 1.3637은 1.3543(실패)과 1.3731(도달) 사이에 있고, 바로 위 1.3773은 실패이며 LOMO 오탐
  4건이 모두 여기서 나왔다. 여유로 치면 약 3 mm 폭이다.

planner별 LOMO BA(서술, 재적합 없음)는 다음과 같다. 기준은 planner 안에서 항상 한 클래스를 예측하므로 0.5다.

| planner | 단위 | 도달 | 트리 BA |
|---|---:|---:|---:|
| astar | 68 | 9 | 0.778 |
| hybrid_astar | 68 | 23 | 0.804 |
| smoothed_low_clearance | 68 | 32 | 0.939 |
| leadin_rescue_k3 | 68 | 37 | 0.916 |
| leadin_rescue_k6 | 20 | 12 | 0.813 |
| leadin_straight | 20 | 12 | 0.813 |
| margin_rescue_08 | 24 | 14 | 1.000 |
| margin_rescue_11 | 24 | 13 | 1.000 |

- 트리의 이득은 planner 지문(P2-2 우려)에서만 오지 않는다. 모든 planner 안에서 BA가 0.77 이상이다.
- **개선폭의 구성**: 단위 139개는 `bottleneck_w`가 정확히 0.645로, 중심선이 장애물에서 0.1 m 떨어져 있다.
  - 구성은 A* 59개와, A* 경로로 fallback한 후처리·구제 단위 80개다. 139개 모두 미도달이고 전체 미도달의 67%다.
  - 기준 모형의 오탐 104건 중 80건이 이 fallback 단위에서 나왔다. planner 이름이 "경로가 A*와 같다"는 사실을 가린 탓이다.
  - 이 139개를 빼고 남은 221 단위(도달 152, 미도달 69)에서는 LOMO 트리 BA 0.882(125/152, 65/69), 기준 0.721
    (120/152, 45/69)로 차이가 +0.16이다.
  - 판정을 바꾸지는 않지만, +0.257 중 일부는 이 자명한 fallback 단위에서 온다.
- 충돌 시점(서술): `driving_collision` episode 중 `start`(3 s 이내)는 222건, `middle`은 402건, `goal_approach`는
  0건이다. 출발 직후 충돌은 전체 충돌의 36%이고, planner별로는 27%(A*)–50%(k6)다. planner별 개수는 `decision.json`에 있다.

### 해석과 한계

- 이 결과는 **개발 선택**이다. 노출된 68 query에서 고른 규칙이므로, "경로 국소 여유가 폐루프 도달을 설명한다"는
  주장은 스텝 ②(새 지도 held-out)를 통과하기 전에는 하지 않는다.
- 같은 경로를 공유하는 단위(72 묶음)가 있어 독립 관측은 184 경로다. LOMO는 지도 단위라 누출은 없지만, BA는
  중복 경로에 가중된 값이다.
- 11-25 여유 상향 연구("검증 여유가 도달을 가르지 않음")와는 들어맞기보다 긴장 관계다. 비-A* 경로에서는
  `bottleneck_w`가 대략 1 + 2×`min_clearance_w`로, 같은 여유를 다른 척도로 잰 값이다. 이번 규칙은 그 여유에
  약 0.056 m 근처의 문턱이 있다고 말한다. 왜 두 결과가 다른지는 아직 설명하지 않았다.
- 선행: BARN([arXiv:2008.13315](https://arxiv.org/abs/2008.13315))도 경로상 최근접 장애물 거리 같은 지표로 환경
  난이도를 정렬한다. 따라서 "여유가 난이도를 정한다"는 것 자체는 새롭지 않다. 이 연구가 더하는 것은 두 가지다.
  차폭으로 정규화한 임계를 고정해 미사용 지도에서 검증하는 것, 그리고 planner별 폐루프 도달로 판정하는 것이다.
- 사전 등록 3차 검토가 남긴 한계(0.05 m 미만 왕복 경로의 footprint 방향)는 이 실행에서 발생 여부를 확인하지 않았다.

### 다음 (사용자 결정 필요)

스텝 ②: `rule.json`을 고정한 held-out이다. 새 생성 seed는 2108 이후를 쓰고, 새 주행 seed를 쓰며, 층화하지 않는다.
planner는 A*, 팽창 A*, Hybrid A*, `smoothed_low_clearance`이고, 주행 전에 예측을 저장(hash)한다. 이 스텝은
별도 사전 등록·독립 검토·사용자 착수 승인이 필요하다.
