# 해상도 분리 held-out (조향 S2, 사전 등록)

상태: **사전 등록**. 결과 없음. 절차는 스텝 ②·③′와 같다.

1. 이 문서·runner·테스트를 커밋하고 독립 검토를 받는다.
2. `predict`를 한 번 실행하고 예측을 커밋한다.
3. `drive`를 한 번 실행한다.

## 배경과 승인

- 스텝 ②(`docs/FAILURE_RULE_HOLDOUT.md`): 고정 규칙(`bottleneck_w` ≤ 1.364이면 미도달)이 같은 생성기·0.2 m 격자의
  미사용 지도에서 지지됐다. 임계를 넘는 1차 단위는 81개 중 80개가 도달했다.
- 스텝 ③′(`docs/CORRIDOR_RULE_HOLDOUT.md`): 벽-틈 family·0.1 m 격자에서 위쪽(임계 이상이면 도달)이 반증됐다
  (정밀도 0.41, 대조군 0.53). family와 해상도가 함께 바뀌어 원인을 나눌 수 없었다.
- 결과 후 조향 점검(2026-12-02, **조정**)은 S2를 권고했다. 스텝 ② 생성기를 그대로 두고 격자만 0.1 m로 바꿔 해상도를
  분리하고, footprint 여유 관찰을 2차 예측으로 붙이는 것이다.
- 사용자는 2026-12-02 "ㅇㅇ S2 진행해줘, 루프로 끝까지"로 승인했다.

## 질문

- **1차(판정)**: 스텝 ②와 같은 물리 지도를 0.1 m 격자로 다룰 때, 임계를 넘는(`bottleneck_w` > 1.364) 경로가 도달하는가.
  기준은 정밀도 0.80이다.
- **2차(따로 등록, 1차를 대신하지 않음)**: 팽창 A* 1차 단위에서 footprint 여유(`min_clearance_w`)가 0인 경로의
  도달률이 양수인 경로보다 0.25 이상 낮은가.

### 예상 (미리 공개)

- **예상 판정: 등록하지 않는다(예상 없음).** 결과 보고에서 "예상대로"·"예상과 반대"라는 표현을 쓰지 않는다.
  근거는 양쪽을 가리킨다.
  - 1차의 근거
    - 스텝 ②(같은 물리 세계, 0.2 m)에서는 임계 위 80/81이 도달했다.
    - 스텝 ③′(다른 family, 0.1 m)에서는 임계 위 36 단위 중 17개만 도달했다.
    - 생성기 점검을 보면 0.1 m에서 팽창 A* 경로의 `bottleneck_w`는 거의 늘 1.61이다(여유 0.25 m, 스텝 ②는 0.30 m).
      footprint 여유 0인 경로도 절반쯤이다.
  - 2차의 근거
    - 스텝 ③′의 팽창 A*: footprint 0인 경로 5/23, 양수 9/9 도달(차 0.78).
    - 스텝 ②의 팽창 A*: footprint 0인 경로 7개 중 6개 도달.
  - 둘 다 결과를 본 뒤의 관찰이라, 여기서 처음으로 사전 등록해 시험한다.

## 지도 (`results/resolution_rule_holdout.py`)

| 항목 | 값 |
|---|---|
| 생성기 | `results/leadin_holdout.py`의 `generate` 그대로(스텝 ②와 같은 3 family, 장애물 경계는 0.2 m 격자선 위) |
| 격자 | 같은 사각형을 **0.1 m**로 다시 래스터화한다(72×104). 장애물 경계가 0.2 m 격자선 위라 각 신규 지도의 두 래스터가 나타내는 장애물은 같다(predict가 지도마다 0.1 m 2×2 블록 = 0.2 m 셀을 확인). 스텝 ②에서 주행한 지도·잡음 실현·계획 성공 단위와 같다는 뜻은 아니다 |
| query | 생성기의 두 query 그대로(끝점 여유는 생성기가 0.2 m 지도에서 확인. 물리 형상이 같다) |
| 지도 seed | 2210부터 순서대로, family마다 신규 지도 8개, 총 24개. query 최대 48 |
| 신규성 | 0.2 m 생성 지도로 비교한다. 비교 대상은 스텝 ②의 inventory(커밋 yaml, 개발·smoke, 2000–2107), 스텝 ②가 훑은 2108–2185, 생성기 점검 3006–3011, 이 runner의 테스트 seed 1990–1992다. exact hash·IoU ≥ 0.9면 건너뛴다(재추첨 없음). 벽-틈 family 지도(2186–2209)는 구조가 달라 비교하지 않는다 |
| 주행 seed | 71, 72, 73 (새 값). 잡음 동일 |
| planner·규칙 | 스텝 ②·③′와 같다. A*, 팽창 A*(계획 전용 0.29 m), Hybrid A*, smoothed, timeout 2.0 s. `rule.json` sha256 `371bc17f…` 동결, 분기값은 `rule.json`에서 읽는다 |
| 두 단계 | 스텝 ②의 `plan_case`, `case_rows`, `recompute_predictions`, `committed_in_git`, replay plugin을 그대로 쓴다 |

### 생성기 점검 (계획만, 주행 없음)

점검 seed 3006–3011, 12 query에서 네 planner를 두 번 계획했다. 기록은
`pipeline-logs/raceplan/runs/resolution_generator_check_20261202.txt`에 있다.

| planner | 관측 |
|---|---|
| 물리 형상 | 12 query 모두 0.2 m 지도와 같다 |
| raw A* | 대부분 `bottleneck_w` 0.32(벽에 붙음). 1.37·0.48이 한 번씩 |
| 팽창 A* | 12/12 계획. 1.61(한 번 1.65). footprint 여유 0이 6개, 양수(0.02–0.31)가 6개 |
| Hybrid A* | 계획 8/12(timeout 4). 1.04–1.54, 한 번 3.84 |
| smoothed | 1회차 2/12, 2회차 0/12 계획. 나머지는 timeout |

- 판정에 주는 영향은 다음과 같다.
  - 1차 대상의 예상 구성은 팽창 A* 약 48(1.61), Hybrid의 임계 위 경로 약 16, smoothed 0–몇 개다.
    raw A*는 자기 경로와 같아 늘 1차 집합 밖이다.
  - Hybrid A*는 `xy_resolution` 0.5 m와 미터 단위 충돌 검사를 써서, 격자가 바뀌어도 timeout 말고는 경로가 거의 같을
    것이다(직접 대조하지 않음). 그래서 1차 판정과 별도로 팽창 A* 단독 정밀도를 이름 있는 필드로 내고, 해석 행을 고정한다.
  - smoothed는 0.1 m에서 거의 계획하지 못하므로 사실상 빠진다(planning 실패로 제외·집계).
  - 2차 두 군은 family와 겹친다. 점검에서 footprint 0은 slalom 3/4, staggered 3/4, offset_islands 0/4였다.
- 해상도를 바꾸면 팽창 A* 경로의 여유(0.30 → 0.25 m)와 경로 모양(격자 계단)이 함께 바뀐다. 이 시험은 "격자 해상도"라는
  묶음 전체의 효과를 본다.

## 판정 (결과를 보기 전에 고정)

1차 단위: 경로가 있는 query×planner 중 같은 query의 raw A* 경로와 (x, y)가 같지 않은 단위. 라벨은 3 seed 중 2 이상 도달.

### 1차

대상은 1차 단위(모든 planner) 중 `bottleneck_w` > 1.36374…(`rule.json` 분기값)인 단위다.

| 조건 | 판정 |
|---|---|
| 대상 8개 미만 또는 대상 지도 4개 미만 | `untested` |
| 도달 비율 ≥ 0.80 (허용오차 1e-9) | `confirmed` |
| 그 밖 | `refuted` |
| 실행 중 예외, 경로·상태·입력 불일치(주행 전 무결성 검사 실패 포함, `aborted.json`의 `stage`로 구분) | `aborted` |

### 2차 (따로 등록, 1차를 대신하지 않음)

| 조건 | 판정 |
|---|---|
| 팽창 A* 1차 단위 중 footprint 0 군 또는 양수 군이 8개 미만, 또는 지도 4개 미만 | `untested` |
| 양수 군 도달률 − 0 군 도달률 ≥ 0.25 (허용오차 1e-9) | `confirmed` |
| 그 밖 | `refuted` |

2차가 `confirmed`여도 다음 규칙(S3)의 근거로 쓰려면 family 안에서도 방향이 같아야 한다. 조건은 두 가지다.

- 두 군이 각각 4 단위 이상인 family가 하나 이상 있다.
- 그런 family 모두에서 양수 군 도달률이 0 군보다 높다.

이 조건은 `evidence_for_follow_up`으로 기록한다.

### 해석 (고정)

| 판정 | 해석 |
|---|---|
| 1차 `confirmed`, 팽창 A* 단독도 8 단위 이상·정밀도 ≥ 0.80 | 이 생성기의 신규 0.1 m 표본에서 등록 기준을 충족했다. 스텝 ②의 위쪽 주장이 이 표본까지 넓어진다. 스텝 ③′ 실패의 원인은 귀속하지 않는다 |
| 1차 `confirmed`이지만 팽창 A* 단독(8 단위 이상) 정밀도 < 0.80 | 합친 정밀도는 기준을 넘었지만 다른 planner 덕분이다. "해상도 무관"을 주장하지 않는다 |
| 1차 `confirmed`이지만 팽창 A* 임계 위 단위 < 8 | 팽창 A* 단독은 미시험이다. "해상도 무관"을 주장하지 않는다 |
| 1차 `refuted` | 이 생성기의 신규 0.1 m 표본에서 등록 기준에 못 미쳤다. 스텝 ②의 위쪽 주장은 0.1 m에서 보이지 않았다. 해상도는 팽창 실효 여유, 경로 모양, 벽시계 timeout을 함께 바꾸며, 그중 어느 것인지 귀속하지 않는다 |
| 1차 `untested` | 임계 위 경로가 부족하다 |
| 2차 `confirmed` + family 조건 충족 | 팽창 A*에서 footprint가 장애물에 닿는 경로는 그렇지 않은 경로보다 뚜렷이 덜 도달한다. 다음 규칙(방향 고려 여유, S3)의 후보 근거가 된다 |
| 2차 `confirmed` + family 조건 미충족 | 합친 비교에서는 갈렸지만 family 교락을 배제하지 못한다. S3 근거로 쓰지 않는다 |
| 2차 `refuted` | footprint 접촉이 팽창 A*의 도달을 등록 기준만큼 가르지 않는다. S3는 근거가 약하다 |
| 2차 `untested` | 한 군의 단위나 지도가 부족하다 |

- 결과를 본 뒤 임계·대상·기준을 바꾸지 않는다. 같은 seed로 재실행하지 않는다.
- 후속은 판정과 무관하게 조향 점검 후 사용자 결정이다.
- 조향 기준: 1차가 `refuted`이고 2차가 S3 근거(`confirmed` + family 조건)가 아니면 같은 계열 연속 음성(필수 시점 3)으로
  보고 전환(기능·GUI 복귀)을 검토한다.

## 조향 권고와의 차이 (결과 보기 전)

| 항목 | 권고 | 이 등록 | 이유 |
|---|---|---|---|
| 1차 대상 | 임계 위 1차 단위 정밀도 | 같음. 팽창 A* 단독 정밀도를 이름 있는 필드로 함께 내고 해석 행 추가 | Hybrid는 해상도에 거의 불변이라 합친 정밀도를 끌어올릴 수 있다(착수 전 점검 P1) |
| 2차 | footprint 0 군 대 양수 군, 군별 8 단위 | 군별 지도 4개 하한, family별 서술, S3 근거 조건 추가 | 점검에서 footprint 0이 family와 겹쳤다 |
| 예상 공개 | 예상 판정 한 줄 | "예상 없음"으로 등록하고 표현 금지 | 노출 근거가 양쪽을 가리킨다 |
| 생성기 점검 seed | 3006+ | 3006–3011 | 6 지도·12 query, 2회 반복 |

## 서술 지표 (판정에 쓰지 않음)

- 1차 대상의 planner별 단위·도달, 지도별 도달 목록.
- 본 planner(Hybrid, smoothed) 1차 단위의 BA: 규칙, planner 이름 기준, 비겹침 기준.
- 아래쪽(본 planner, `bottleneck_w` ≥ 1.0이고 미도달 예측) 단위·실패 수.
- planner별 계획 성공·도달, planning 실패 제외 수, 충돌 시점.

## 실행

```powershell
.venv/Scripts/python.exe results/resolution_rule_holdout.py predict `
  --output-dir results/raw/resolution_rule_holdout_20261202 --prereg-commit <사전 등록 최종 커밋 = 실행 시점 HEAD>
# results/analysis/resolution_rule_holdout_20261202/predict/ 로 복사(inputs 제외) → 전체 pytest → 예측 커밋
.venv/Scripts/python.exe results/resolution_rule_holdout.py drive `
  --output-dir results/raw/resolution_rule_holdout_20261202 --prereg-commit <같은 커밋> --predictions-commit <예측 커밋>
```

predict는 다른 무거운 작업(전체 pytest 등) 없이 실행한다. 벽시계 timeout 때문이다. predict는 HEAD가 사전 등록 커밋
자체일 때만 실행된다(조상이면 거부).

- 예측 커밋 직후 `git ls-tree --name-only <예측 커밋> results/analysis/resolution_rule_holdout_20261202/predict/paths/`의
  파일 목록이 `protocol_predict.json`의 `paths_sha256` 키와 같은지 확인한다(커밋만으로 경로를 복원할 수 있는지).
- 결과 보고에서 2차는 `verdict`와 `evidence_for_follow_up`을 함께 쓴다. `confirmed`인데 `evidence_for_follow_up`이
  거짓이면 "합산 차이만 확인, S3 근거 아님"으로 적는다(출력의 `interpretation` 문장은 두 경우가 같다).

## 한계

- 1차는 사실상 팽창 A* 한 planner(1.61)와 해상도에 거의 불변인 Hybrid의 시험이다. smoothed는 0.1 m에서 거의 timeout이다.
- 해상도 효과는 실효 여유, 경로 모양(A* 셀 중심, 시작·목표가 0.1 m 셀 모서리에 놓임), 벽시계 timeout이 묶인 효과다.
  셋을 나누지 않는다.
- 차량·추종기·잡음은 하나로 고정했다.
- 2차는 노출 자료에서 본 관찰을 처음 사전 등록한 것이다. family와 겹치고, 군당 약 24 단위인 데다 지도 안에서 상관이
  있어 검정력이 낮다.
- 런타임 검사: predict는 family마다 8개를 채웠는지와, 지도마다 0.1 m 래스터가 0.2 m 지도와 같은지 확인하고, 아니면 중단한다.
- `results/inflated_astar_planner.py` docstring의 반경 설명은 0.2 m 격자 전제다. 스텝 ②가 hash로 참조하는 파일이라
  고치지 않는다. 0.1 m에서 팽창 A* 경로의 여유는 0.25 m다.
- 테스트는 seed 1991로 계획·주행하고, 1990·1992는 지도 생성만 한다.

## 독립 검토

사전 등록 커밋 `b15f698` 뒤 받는다. 이번에는 codex(`openai-codex/gpt-6.2-astra`)가 응답했다.

### 1차 검토 (`b15f698`, codex): 수정 후 재검토

| 지적 | 조치 |
|---|---|
| P1 테스트가 생성하는 seed 1990이 신규성 비교에서 빠짐 | `SMOKE_SEEDS`를 1990–1992로 넓혀 inventory에 넣고, 테스트는 1990 포함을 리터럴로 단언 |
| P1 고정 해석이 설계보다 강함(같은 것은 두 래스터의 장애물뿐, 팽창 A* 0 단위여도 일반 해석이 나감) | 일반 해석을 "이 생성기의 신규 0.1 m 표본에서 기준 충족/미달"로 약화, ③′ 원인 귀속 삭제. 팽창 A* 임계 위 8 단위 미만이면 `confirmed_inflated_untested` 해석 |
| P2 predict가 prereg 커밋의 후손에서도 실행됨 | predict는 HEAD = prereg 커밋일 때만 실행(테스트 추가). drive의 조상 검사는 유지 |
| P2 주행 전 무결성 실패가 `aborted` 기록을 남기지 않음 | 검증 실패를 `aborted.json`(`stage: verify`)로 기록, 그 출력의 재주행 거부 |
| P2 family 조건 음성 테스트가 합산 차이까지 무너뜨림 | 합산 차 0.50을 유지하고 한 family만 동률인 합성 행으로 교체 |
| P3 래스터 상수 출처가 둘 | `fine_grid`가 ③′ rasterizer의 해상도 일치를, `check_pool`이 생성기 지도 0.2 m를 확인 |

### 2차 검토 (`a81de44`, codex): 실행 가능

| 지적 | 조치 |
|---|---|
| P1 없음 | — |
| P2 2차 `interpretation`이 family 조건 미충족 때도 같은 문장 | 판정식은 그대로. 결과 보고에서 `evidence_for_follow_up`을 함께 쓰는 규칙을 실행 절에 고정 |
| P2 경로 파일의 git 수록은 검증하지 않음 | 예측 커밋 직후 `ls-tree` 목록과 `paths_sha256` 키 대조를 실행 절에 고정 |
| P3 팽창 A* 단독 정밀도 값 단언 없음 | 테스트에 `inflated_only.precision_reached` 단언 추가 |
