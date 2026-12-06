# 추종기 선택 기능 계획

상태: 계획(2026-12-06). 구현은 아래 "사용자 결정"이 정해진 뒤 단계별로 진행한다.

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
  최소 여유, 경로·계획 상태 등)이 지금과 같아야 한다. 계획 시간 두 열(`planning_time_ms`, `runner_planning_time_ms`)은
  `perf_counter`로 잰 시간이라 실행마다 달라지므로 비교에서 뺀다. 데모 시나리오 seed 0–2로 전후를 비교하는 회귀 테스트를 먼저 만든다.
- **연구 재현성**: `PurePursuitConfig`의 필드와 `run_episode`가 `PurePursuitConfig`를 받는 호출 방식을 바꾸지 않는다.
  `research_engine.py`가 이 둘을 그대로 쓰고, 설정을 `asdict`로 manifest에 남기기 때문이다.
  봉인 파일(`results/analysis/**`, 날짜 붙은 runner, 그 플러그인)과 `research_*.py`는 수정하지 않는다.
- **속도 제어 공통**: 처음 추가하는 추종기들은 조향만 다르고, 속도 PID·목표 속도·접근 감속은 공유한다.
  그래야 조향 방식 차이만 비교된다. 속도까지 함께 정하는 추종기(MPC 등)는 화면에 따로 표시한다.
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
| `stanley` | 앞바퀴 기준 방향 오차 + `atan(k·e / v)` | Hoffmann et al., ACC 2007 | 없음 | T-1 |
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
    F --> PP["PurePursuitController<br/>(기존, 그대로)"]
    F --> ST["StanleyController 등"]
    F --> U["사용자 추종기"]
    PP --> K["run_episode<br/>command(pose, speed, dt)"]
    ST --> K
    U --> K
```

- **인터페이스**: `controllers/base.py`에 `Tracker`를 둔다. 생성자는 `(path, vehicle, config)`,
  메서드는 `command(pose, speed, dt) -> ControlCommand`다. 지금 `PurePursuitController`가 이미 이 모양이라 코드는 그대로 두고 기반 클래스만 붙인다.
- **설정**: 추종기마다 설정 dataclass를 둔다(`StanleyConfig` 등). 모두 `target_speed`, `max_steering_angle`, `speed_pid`를 가진다.
  `run_episode`가 회복 동작에서 `tracker_config.target_speed`를 읽기 때문이다. `PurePursuitConfig`는 바꾸지 않는다.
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
| T-1 | 인터페이스·registry 분리, Stanley 추가, 실행 단위로 하나 선택(CLI·suite·GUI), manifest `tracker_kind` | 기본 동작 동일 테스트(계획 시간 열 제외) 통과. Stanley 단위 테스트(직선 수렴, 일정 곡률 원에서 오차 상한, 조향 한계, 같은 seed 결정성). 데모에서 `--tracker stanley` 실행이 끝까지 돌고 탐색기에 추종기가 표시됨. 기본 게인과 근거 기록 |
| T-2 | 실행 비교에서 추종기만 다른 A/B 허용 | 같은 planner·seed 짝의 지표 변화가 B − A로 보이고, 다른 조건이 섞이면 지금처럼 거부 |
| T-3 | 한 실행 안 planner × 추종기 조합 | CSV `tracker` 열, 분석 그룹 키, 리더보드·행렬에서 조합별 도달, Paired Δ 기준을 "같은 추종기 안 planner" 또는 "같은 planner 안 추종기"로 선택. 기존 실행(열 없음)도 그대로 열림 |
| T-4 | adaptive Pure Pursuit, rear-wheel feedback, LQR, 게인 설정 파일 | 추종기별 단위 테스트와 기본 게인 근거 |
| T-5 | 사용자 추종기 파일(사용자 플래너 로더 재사용), 편집기·watch 연동 | 예외는 그 추종기 에피소드만 새 상태(예: `tracking_error`)로 기록하고 나머지 비교는 계속. 오류 위치 표시 |
| T-6 | MPC | 의존성 결정 뒤. 실행 시간과 exe 크기 측정 |

각 단계는 지금까지와 같이 한 단계씩 구현 → 전체 테스트 → CI → 탐색기 화면 확인 순서로 끝낸다.

## 7. 위험

- **튜닝 편향**: 기본 게인이 한 추종기에 유리하면 추종기 비교가 왜곡된다. 3절의 개발 지도 고정 규칙과 화면 표시로 줄인다.
  추종기 비교 결과를 연구 주장으로 쓰려면 지금의 사전 등록 절차를 따로 거친다.
- **기본 동작 회귀**: 추종기 생성 경로가 바뀌면서 Pure Pursuit 결과가 미세하게 달라질 수 있다. 3절의 동일성 테스트를 T-1 첫 커밋에 넣는다.
- **실행 시간**: 조합 실행은 planner × 추종기 × seed로 늘어난다. 새 실행 대화상자에 예상 에피소드 수를 표시한다.
- **화면 복잡도**: 리더보드·행렬에 축이 하나 늘어난다. T-3에서는 "추종기 고정 보기"(지금 화면)를 기본으로 두고, 조합 보기를 따로 둔다.

## 8. 사용자 결정

1. 첫 추가 추종기: Stanley(권장). 구현이 작고, Pure Pursuit과 기준점(앞바퀴·후륜)이 달라 차이를 보기 좋다.
2. 범위: T-1–T-2까지(실행 단위 선택과 A/B 비교) 또는 T-3 조합 행렬까지.
3. MPC를 위해 QP 솔버 의존성을 더할지(T-6).
