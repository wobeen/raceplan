# 추종기 안내

RacePlan은 경로를 따라가는 추종기(tracker)를 고를 수 있습니다. 기본값은 지금까지와 같은 `pure_pursuit`이고, 추종기를
지정하지 않은 실행은 추종기 기능을 넣기 전과 같은 궤적·판정을 냅니다(`tests/test_trackers.py`의 golden 비교).
설계와 단계 기록은 [추종기 선택 계획](TRACKER_PLAN.md)에 있습니다.

## 1. 내장 추종기

| 이름(`--trackers`) | 방식 | 기본 파라미터 | 참고 |
|---|---|---|---|
| `pure_pursuit` | 고정 전방 주시점 기하 추종. 기존 `PurePursuitController` 그대로 | lookahead 0.8 m | Coulter 1992 |
| `stanley` | 앞바퀴 기준 방향 오차 + `atan(gain·e / (softening_speed + v))` | gain 2.0, softening_speed 0.2 m/s | Hoffmann et al. 2007 |
| `adaptive_pure_pursuit` | 주시 거리 = clamp(min + gain·v, min, max) | min 0.4 m, gain 0.3 s, max 1.0 m | Snider 2009 |
| `rear_wheel_feedback` | 후륜 기준 곡률 명령 `κcosθ/(1−κe) − k_θ·θ − k_e·sinc(θ)·e` | heading_gain 4.0, lateral_gain 8.0 | Paden et al. 2016 |
| `lqr` | `[횡오차, 방향 오차]` 운동학 오차 모델의 이산 LQR + 곡률 앞먹임 | lateral_weight 16, heading_weight 0.5, steering_weight 1, min_speed 0.2 m/s | Snider 2009, Paden et al. 2016 |
| `mpc` | `[횡오차, 방향 오차, 속도 오차]`, 입력 `[조향 − 앞먹임, 가속]`의 제약 QP(OSQP), 수평선 12 × 0.1 s | lateral 8, heading 2, speed 1, steering 0.5, acceleration 0.1, steering_rate 0.5 | Paden et al. 2016, Stellato et al. 2020 |

- `mpc`는 선택 의존성 OSQP가 필요합니다. Python 설치는 `pip install "raceplan[mpc]"`, Windows exe에는 들어 있습니다.
  없으면 실행 전에 이유와 함께 거부합니다.
- 조향 한계(0.45 rad)는 모든 추종기가 같습니다. MPC의 가속 한계는 속도 PID 출력 한계(−3 … 2 m/s²)와 같습니다.
- QP가 풀리지 않으면(OSQP 상태가 solved·solved inaccurate가 아님) MPC는 그 스텝에서 곡률 앞먹임 조향을 유지하고 최대로 감속합니다.

## 2. 공정성 규칙

- **조향만 교체**: MPC를 뺀 추종기는 조향 규칙만 다르고, 경로 진행 위치·접근 감속·속도 PID는 `PathTracker` 하나를 함께 씁니다.
  `PathTracker` + Pure Pursuit 조향이 기존 `PurePursuitController`와 명령 단위로 같은지 테스트로 확인합니다.
- **MPC**: 같은 목표 속도 프로필(목표 속도·접근 감속)을 따르되 가속까지 스스로 정합니다. manifest에
  `joint_speed_control: true`로 표시됩니다. 탐색기(실행 목록·리더보드·Inspector·실행 비교)는 이름 뒤에 "(조향+가속)",
  HTML·PNG 리포트는 "(steering+acceleration)"을 붙여 구분합니다.
- **같은 경로**: 경로는 planner마다 한 번 계획하고 모든 추종기가 그 경로를 같은 seed·잡음으로 주행합니다.
- **같은 지표**: 추종 오차는 추종기와 무관하게 후륜 축 중심에서 경로 선분까지의 거리로 잽니다. 추종기 내부의 오차 정의는 지표가 아닙니다.

## 3. 기본 게인을 고른 방법 (2026-12-06)

추종기 순위는 게인에 크게 좌우됩니다. 기본 게인은 아래 개발용 입력에서 한 번 고르고 고정했습니다. 벤치마크 v1(seed_maps
500–515)과 연구 held-out 자원은 쓰지 않았습니다.

| 항목 | 값 |
|---|---|
| 지도 | `scenarios/demo.yaml`, `scenarios/validation_open.yaml`, `raceplan.seed_maps` 3종(`offset_islands`, `staggered_windows`, `gate`) 기본값 × seed 600–603 (이번에 추종기 조정용으로 새로 노출) |
| 경로 | `astar`, `hybrid_astar`, 팽창 0 m → 경로 28개 |
| 주행 | seed 0–2, 잡음 초기 위치 0.01 m·조향 0.01 rad → 후보마다 84 에피소드 |
| 기준 | 도달 수가 많은 순, 같으면 도달 에피소드의 추종 오차 RMSE 중앙값이 작은 순 |

| 추종기 | 후보 격자 | 고른 값 | 도달 / 84 | RMSE 중앙값 (m) |
|---|---|---|---|---|
| `pure_pursuit` | (고정) | lookahead 0.8 | 63 | 0.0077 |
| `stanley` | gain {0.5, 1, 2, 4} × softening {0.2, 0.5, 1} | 2.0, 0.2 | 66 | 0.0075 |
| `adaptive_pure_pursuit` | min {0.4, 0.6} × gain {0.3, 0.6, 1} × max {1, 1.5} | 0.4, 0.3, 1.0 | 69 | 0.0104 |
| `rear_wheel_feedback` | heading {1, 2, 4} × lateral {2, 4, 8} | 4, 8 | 69 | 0.0035 |
| `lqr` | lateral {1, 4, 16} × heading {0.5, 1, 4} (steering 1) | 16, 0.5 | 69 | 0.0030 |
| `mpc` | lateral {2, 8} × heading {0.5, 2} × steering_rate {0.5, 2} | 8, 2, 0.5 | 69 | 0.0034 |

주의:

- 이 표는 기본값을 정한 기록이지 추종기 비교 결과가 아닙니다. 같은 입력에서 고르고 같은 입력으로 잰 값이라 낙관적입니다.
- 고른 값으로 84 에피소드를 다시 돌려 확인했습니다(MPC는 아래 polishing 변경 뒤): 도달 수와 RMSE 중앙값이 표와 같았습니다.
- 여섯 추종기 모두에서 실패한 에피소드는 15개이고, 15개 모두 `astar` 경로의 충돌입니다(팽창 0의 A* 경로는 차체가
  장애물에 겹치는 약한 기준, [LITERATURE_GAP](LITERATURE_GAP.md) 8.2). 나머지 실패는 Pure Pursuit 6개·Stanley 3개뿐입니다.
- MPC는 조정 뒤 OSQP의 polishing을 껐습니다(해 근처 활성 제약이 없을 때 표준 출력에 메시지가 찍혀 실행 로그를 덮음).
  허용 오차 1e-7은 그대로이고, 다시 돌린 결과는 위와 같습니다.
- 추종기 비교를 연구 주장으로 쓰려면 사전 등록 → 독립 검토 → 1회 실행 절차를 따로 거쳐야 합니다([연구 절차](COMMIT_PLAN.md)).

## 4. 쓰는 법

```powershell
# 같은 경로를 세 추종기로
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --planners astar hybrid_astar --trackers pure_pursuit stanley lqr --simulation-seeds 0 1 2 --output-dir results/raw/trackers

# 게인 바꾸기: kind -> {파라미터: 값}
.\.venv\Scripts\raceplan-workflow.exe scenarios/demo.yaml --trackers stanley --tracker-config trackers.yaml --output-dir results/raw/stanley_k3
```

```yaml
# trackers.yaml
stanley:
  gain: 3.0
lqr:
  lateral_weight: 8.0
```

- 추종기가 둘 이상이면 에피소드는 (planner, 추종기, seed)로 구분되고, 짝비교는 두 가지입니다.
  - planner 비교: 같은 추종기에서 planner − 기준 planner(`--baseline`).
  - 추종기 비교: 같은 planner에서 추종기 − 기준 추종기(`--baseline-tracker`, 기본은 첫 추종기).
- suite YAML: `trackers: [pure_pursuit, stanley]`, `custom_trackers: [my_steering.py:MySteering]`, `tracker_config: trackers.yaml`,
  `baseline_tracker: pure_pursuit`(경로는 YAML 파일 기준).
- 추종기 하나씩 다른 두 실행(예: `pure_pursuit` 실행과 `stanley` 실행)은 탐색기 `실행 비교`에서 "추종기 A → B"로 비교됩니다.

## 5. 내 조향 규칙

[examples/my_steering.py](../examples/my_steering.py)를 복사해 `name`과 `steer()`를 구현합니다.

```python
from raceplan.controllers import SteeringLaw

class MySteering(SteeringLaw):
    name = 'my_steering'

    def steer(self, pose, speed, state):
        # pose: 후륜 축 Pose2D(x, y, yaw), speed: m/s(출발 때 0)
        # state.path, state.geometry(project()로 가장 가까운 점·방향·횡오차·곡률), state.vehicle,
        # state.nearest_index, state.max_steering_angle, state.dt
        return 0.0          # 조향각(rad). (조향각, 기준 경로 인덱스)도 가능
```

- `--custom-tracker examples/my_steering.py:MySteering`(여러 번 가능). 파일은 Python 코드로 그대로 실행되므로 신뢰하는 파일만 씁니다.
- 경로마다 클래스 인스턴스를 새로 만듭니다(인자 없는 생성자). `reset(path, vehicle)`을 재정의하면 경로가 바뀔 때 불립니다.
- 반환값은 공통 조향 한계로 잘립니다. 속도 제어는 내장 추종기와 같은 공통 코드입니다.
- `steer()`나 생성자의 예외, 유한하지 않은 반환값은 그 에피소드를 `tracker_error`로 끝내고 `tracker_error_type`·`_message`·
  `_location`(내 코드의 파일·행)을 남깁니다. 나머지 에피소드는 계속 돌고, 내장 추종기·시뮬레이터의 오류는 실행을 멈춥니다.

## 6. 참고문헌

- R. C. Coulter, "Implementation of the Pure Pursuit Path Tracking Algorithm," CMU-RI-TR-92-01, 1992.
- G. M. Hoffmann, C. J. Tomlin, M. Montemerlo, S. Thrun, "Autonomous Automobile Trajectory Tracking for Off-Road Driving:
  Controller Design, Experimental Validation and Racing," *American Control Conference*, 2007.
- J. M. Snider, "Automatic Steering Methods for Autonomous Automobile Path Tracking," CMU-RI-TR-09-08, 2009.
- B. Paden, M. Čáp, S. Z. Yong, D. Yershov, E. Frazzoli, "A Survey of Motion Planning and Control Techniques for
  Self-driving Urban Vehicles," *IEEE Trans. Intelligent Vehicles* 1(1), 2016.
- B. Stellato, G. Banjac, P. Goulart, A. Bemporad, S. Boyd, "OSQP: an operator splitting solver for quadratic programs,"
  *Mathematical Programming Computation* 12(4), 2020.
