# 추종기 선택 기능 계획

상태: T-1–T-6 구현(2026-12-06, 사용자 지시 "오키 전체 계획을 끝까지 진행해줘"). 사용 안내와 기본 게인 기록은
[추종기 안내](TRACKERS.md). 아래는 계획 당시의 기록이고, 8절에 결정과 계획과 달라진 점을 적었다.

## 1. 배경

- 지금은 모든 실행이 같은 추종기 하나를 쓴다. 조향은 Pure Pursuit, 속도는 PID다.
  설정은 `defaults.baseline_tracker_config()`(lookahead 0.8 m, 목표 속도 0.8 m/s, 최대 조향 0.45 rad)에 고정되어 있다.
- 추종기는 `simulator/kinematic.py`의 `run_episode`가 `PurePursuitController`를 직접 만들어 쓴다(처음 한 번, 회복 재계획 때 한 번).
  시나리오 YAML, CLI, GUI 어디에서도 바꿀 수 없다.
- README 1절 한계에 적었듯이, planner 순위가 이 추종기 하나에 묶여 있다. 추종기가 바뀌어도 같은 결론인지 확인할 수 없다.

## 2. 목표와 비목표

목표:

1. 실행할 때 추종기를 고른다. 같은 추종기 안에서 planner를 비교하는 지금의 공정성은 그대로 둔다.
2. 같은 planner 경로를 추종기만 바꿔 비교한다. 계획은 planner마다 한 번만 하므로 경로는 같고 추종기 차이만 남는다.
3. 한 실행 안에서 planner × 추종기 조합을 비교한다.
4. 사용자가 자기 추종기를 파일로 넣는다(사용자 플래너와 같은 방식).

비목표: 타이어·관성 같은 동역학 모델, 추종기별 자동 튜닝, 기존 연구 결론의 재해석.

## 3. 지켜야 할 조건

- **기본 동작 동일**: 추종기를 지정하지 않은 실행은 궤적 CSV와 `comparison.csv`의 결정적 열(결과, 추종 오차, 완료 시간,
  최소 여유, 경로·계획 상태 등)이 지금과 같아야 한다. 계획 시간 두 열은 실행마다 달라지므로 비교에서 뺀다.
  `planning_time_ms`는 planner가 보고한 값이고 `runner_planning_time_ms`는 실행기가 `perf_counter`로 잰 값이다.
  manifest도 소스 해시가 코드와 함께 바뀌므로 비교하지 않는다. 데모 시나리오 seed 0–2로 전후를 비교하는 회귀 테스트를 먼저 만든다.
- **연구 재현성**: `PurePursuitConfig`의 필드와 `run_episode`가 `PurePursuitConfig`를 받는 호출 방식을 바꾸지 않는다.
  `research_engine.py`가 이 둘을 그대로 쓰고, 설정을 `asdict`로 manifest에 남기기 때문이다.
  봉인 파일(`results/analysis/**`, 날짜 붙은 runner, 그 플러그인)과 `research_*.py`는 수정하지 않는다.
- **조향만 교체, 속도 제어는 하나**: 추종기는 횡방향 조향 규칙만 바꾼다. 종방향(속도 PID·목표 속도·접근 감속)은
  모든 추종기가 같은 구현 하나를 쓰고, 값도 `baseline_tracker_config()`의 것을 그대로 쓴다. 추종기마다 PID를 따로 가지면
  구현·게인 차이가 섞여 비교가 공정하지 않다. 속도까지 함께 정하는 방식(MPC)은 예외로 두고 화면에 따로 표시한다.
- **지표 정의 공통**: 추종 오차는 지금처럼 `path_tracking_error`(경로 선분까지 거리)로 모든 추종기에 똑같이 잰다.
  추종기 내부의 오차 정의(Stanley의 앞바퀴 기준 오차 등)는 지표로 쓰지 않는다.
- **비교 조건 판정**: 추종기 종류나 설정이 다르면 다른 조건이다. manifest에 `tracker_kind`를 더한다.
  이 필드가 없는 기존 실행은 `pure_pursuit`으로 본다. 그래야 이미 저장된 실행끼리의 비교가 깨지지 않는다.
- **공정한 기본 게인**: 각 추종기의 기본 게인은 개발용 지도에서 한 번 정해 고정한다.
  벤치마크 v1이나 연구 held-out 지도는 튜닝에 쓰지 않는다. 고른 근거(지도, seed, 후보 값, 결과)는 이 문서에 남긴다.
  추종기 순위는 게인에 크게 좌우되므로, 화면과 리포트에 "기본 게인" 결과임을 표시한다.

## 4. 추종기 후보

| 이름(`--tracker`) | 방식 | 참고 | 추가 의존성 | 단계 |
|---|---|---|---|---|
| `pure_pursuit` | 전방 주시점 기하 추종(지금 기본) | Coulter 1992 | 없음 | 기존 |
| `stanley` | 앞바퀴 기준 방향 오차 + `atan(k·e / (k_soft + v))`. `k_soft`(> 0)가 정지·저속에서의 발산을 막음 | Hoffmann et al., ACC 2007 | 없음 | T-1 |
| `pure_pursuit_adaptive` | lookahead를 속도에 비례(`L0 + k·v`, 상·하한) | Snider 2009 | 없음 | T-4 |
| `rear_wheel_feedback` | 후륜 기준 방향·횡오차 곡률 피드백 | Paden et al., IEEE T-IV 2016 | 없음 | T-4 |
| `lqr` | 운동학 오차 모델의 이산 LQR(Riccati 반복은 NumPy로) | Snider 2009, Paden et al. 2016 | 없음 | T-4 |
| `mpc` | 선형화 모델 예측 제어, 조향·가속 동시 결정 | Paden et al. 2016 | QP 솔버(예: OSQP) | T-6, 결정 필요 |
| 사용자 추종기 | 파일의 클래스 | — | 없음 | T-5 |

참고문헌(구현 단계에서 README 11절에 추가):

- G. M. Hoffmann, C. J. Tomlin, M. Montemerlo, S. Thrun, "Autonomous Automobile Trajectory Tracking for Off-Road Driving:
  Controller Design, Experimental Validation and Racing," *American Control Conference*, 2007.
- J. M. Snider, "Automatic Steering Methods for Autonomous Automobile Path Tracking," CMU-RI-TR-09-08, 2009.
- B. Paden, M. Čáp, S. Z. Yong, D. Yershov, E. Frazzoli, "A Survey of Motion Planning and Control Techniques for
  Self-driving Urban Vehicles," *IEEE Trans. Intelligent Vehicles* 1(1), 2016.

## 5. 설계

```mermaid
flowchart LR
    C["설정<br/>--tracker, suite tracker:, 새 실행 대화상자"] --> F["make_tracker(path, vehicle, config)"]
    F --> PP["PurePursuitController<br/>(기존 클래스, 기본값·연구용, 그대로)"]
    F --> T["PathTracker"]
    S["조향 규칙<br/>PurePursuitSteering, StanleySteering, 사용자"] --> T
    L["공통 종방향<br/>PID + 접근 감속"] --> T
    PP --> K["run_episode<br/>command(pose, speed, dt)"]
    T --> K
```

- **조향 규칙**: `controllers/steering.py`에 `SteeringLaw`를 둔다. 메서드는 `steer(pose, speed, progress) -> (조향각, 기준점 인덱스)`다.
  `progress`는 경로 위 가장 가까운 점(뒤로 가지 않음)과 남은 거리를 담은 공통 객체다. 조향 한계 적용은 공통 쪽에서 한다.
- **공통 종방향**: `PathTracker(path, vehicle, steering_law, longitudinal)`가 진행 위치 계산, 접근 감속, 속도 PID를 맡고
  `command(pose, speed, dt) -> ControlCommand`를 낸다. 지금 `PurePursuitController`의 해당 부분과 같은 계산이다.
- **Pure Pursuit 두 경로**: 기본값과 연구 runner는 기존 `PurePursuitController`를 그대로 쓴다(바꾸지 않음).
  추종기 비교에서는 `PathTracker(PurePursuitSteering)`를 쓰고, 두 구현이 같은 입력에서 같은 명령을 내는지 동치 테스트로 묶는다.
  그래야 Pure Pursuit 대 Stanley 비교가 같은 종방향 코드 위에서 이뤄진다.
- **설정**: 조향 규칙별 dataclass(`StanleySteeringConfig(k, k_soft)` 등)만 새로 둔다. 목표 속도·최대 조향·속도 PID·접근 감속은
  공통 설정 하나다(`run_episode`가 회복 동작에서 `tracker_config.target_speed`를 읽으므로 공통 설정에 둔다). `PurePursuitConfig`는 바꾸지 않는다.
- **생성**: `controllers/registry.py`의 `TRACKER_FACTORIES`(`experiment.PLANNER_FACTORIES`와 같은 방식)와 `make_tracker()`.
  `run_episode`에서 `PurePursuitController(...)`를 만드는 두 곳을 `make_tracker(...)`로 바꾼다.
  `PurePursuitConfig`가 들어오면 지금과 같은 객체를 만든다.
- **`ControlCommand.target_index`**: Pure Pursuit에서는 주시점 인덱스다. 다른 추종기는 경로 위 기준점 인덱스를 넣고, 의미를 docstring에 적는다.
  지금 시뮬레이터는 이 값을 판정에 쓰지 않는다.
- **명령줄**: `raceplan-workflow`, `raceplan-watch`, `raceplan-suite`(YAML `tracker:`)에 `--tracker NAME`을 더한다.
  게인은 1단계에서는 기본값만 쓰고, 바꾸는 옵션은 T-4에서 `--tracker-config FILE.yaml`로 받는다.
- **저장**: manifest에 `tracker_kind`와 `tracker`(설정 전체)를 남긴다.
  T-3부터 `comparison.csv`에 `tracker` 열을 더하고, 에피소드 키를 (planner, tracker, seed)로 넓힌다.
- **GUI**: 새 실행 대화상자에 추종기 선택을 넣고(T-1은 하나, T-3부터 여러 개), 실행 목록·Inspector·HTML 리포트에 추종기를 표시한다.
  실행 비교(A/B)는 조건 차이가 추종기뿐이면 허용하고, "추종기 A → B"로 표시한다(T-2).
- **exe**: 같은 코드를 묶으므로 따로 할 일은 없다. 추가 의존성이 생기는 MPC만 exe 크기와 라이선스 고지를 확인한다.

## 6. 단계

| 단계 | 내용 | 수용 기준 |
|---|---|---|
| T-1 | 조향 규칙·공통 종방향 분리, Stanley 추가, 실행 단위로 하나 선택(CLI·suite·GUI), manifest `tracker_kind` | 기본 동작 동일 테스트(계획 시간 열·manifest 제외) 통과. `PathTracker(PurePursuitSteering)`와 기존 `PurePursuitController`의 명령 동치 테스트. Stanley 단위 테스트(정지 상태 `v = 0` 출발에서 유한한 조향, 직선 수렴, 일정 곡률 원에서 오차 상한, 조향 한계, 같은 seed 결정성). 데모에서 `--tracker stanley` 실행이 끝까지 돌고 탐색기에 추종기가 표시됨. 기본 게인과 근거 기록 |
| T-2 | 실행 비교에서 추종기만 다른 A/B 허용 | 같은 planner·seed 짝의 지표 변화가 B − A로 보이고, 다른 조건이 섞이면 지금처럼 거부 |
| T-3 | 한 실행 안 planner × 추종기 조합 | CSV `tracker` 열, 분석 그룹 키, 리더보드·행렬에서 조합별 도달, Paired Δ 기준을 "같은 추종기 안 planner" 또는 "같은 planner 안 추종기"로 선택. 기존 실행(열 없음)도 그대로 열림 |
| T-4 | adaptive Pure Pursuit, rear-wheel feedback, LQR, 게인 설정 파일 | 추종기별 단위 테스트와 기본 게인 근거 |
| T-5 | 사용자 조향 규칙 파일(`SteeringLaw` 구현, 사용자 플래너 로더 재사용, 종방향은 공통), 편집기·watch 연동 | 예외는 그 추종기 에피소드만 새 상태(예: `tracker_error`, 추종 오차 지표와 다른 이름)로 기록하고 나머지 비교는 계속. 오류 위치 표시 |
| T-6 | MPC | 의존성 결정 뒤. 실행 시간과 exe 크기 측정 |

각 단계는 지금까지와 같이 한 단계씩 구현 → 전체 테스트 → CI → 탐색기 화면 확인 순서로 끝낸다.

## 7. 위험

- **튜닝 편향**: 기본 게인이 한 추종기에 유리하면 추종기 비교가 왜곡된다. 3절의 개발 지도 고정 규칙과 화면 표시로 줄인다.
  추종기 비교 결과를 연구 주장으로 쓰려면 지금의 사전 등록 절차를 따로 거친다.
- **기본 동작 회귀**: 추종기 생성 경로가 바뀌면서 Pure Pursuit 결과가 미세하게 달라질 수 있다. 3절의 동일성 테스트를 T-1 첫 커밋에 넣는다.
- **실행 시간**: 조합 실행은 planner × 추종기 × seed로 늘어난다. 새 실행 대화상자에 예상 에피소드 수를 표시한다.
- **화면 복잡도**: 리더보드·행렬에 축이 하나 늘어난다. T-3에서는 "추종기 고정 보기"(지금 화면)를 기본으로 두고, 조합 보기를 따로 둔다.

## 8. 사용자 결정과 구현 기록

사용자가 "전체 계획을 끝까지"로 세 결정을 모두 진행으로 정했다.

1. 첫 추종기: Stanley. 이어서 T-4의 세 추종기와 T-5·T-6까지 구현했다.
2. 범위: T-3 조합 실행까지. `comparison.csv`의 `tracker` 열은 T-3 때가 아니라 T-1에서 한 번에 넣었다(스키마를 두 번 바꾸지 않으려고).
3. MPC 의존성: OSQP를 선택 의존성 `raceplan[mpc]`로 더했다(SciPy·Jinja2·MarkupSafe가 함께 옴). Windows exe에는 포함한다.
   pip 기본 설치에는 넣지 않아, 없으면 MPC만 이유와 함께 고를 수 없게 표시된다.

계획과 달라진 점:

- 기본값·연구 runner의 Pure Pursuit은 기존 `PurePursuitController`를 그대로 쓰고, `PathTracker` + Pure Pursuit 조향은 동치
  테스트로만 묶었다. 사용자가 `pure_pursuit`를 고르면 기존 클래스가 돈다(두 구현의 명령이 같으므로 결과도 같다).
- 사용자 추종기 예외 격리는 `steer()`·생성자 호출만 감싼다(`SteeringLawError`). 시뮬레이터·내장 추종기 오류는 그대로 실행을 멈춘다.
- MPC는 OSQP 상태가 solved·solved inaccurate가 아니면 해를 쓰지 않고 곡률 앞먹임 조향 + 최대 감속을 낸다.
- 사용자 추종기 상태 이름은 `tracker_error`, 오류 열은 `tracker_error_type`·`_message`·`_truncated`·`_location`.
- 기본 게인 조정에 seed_maps 600–603(3종)을 새로 노출했다([추종기 안내](TRACKERS.md) 3절).
