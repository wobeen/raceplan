# 표준 벤치마크 세트 v1

같은 조건에서 planner를 돌려 보기 위한 **기능용 고정 입력**입니다. 연구 held-out이 아니며 사전 등록·독립 검토를 거치지
않았습니다. 생성기 기본값 3종·seed 500–503뿐이라 난이도 대표성이나 다른 지도·차량·추종기로의 일반화를 뜻하지 않습니다.
이 표의 수치는 연구 주장(`docs/LITERATURE_GAP.md` 8.3)의 근거가 아닙니다. inflation 0의 A*는 차체가 겹치는 경로를 내는
약한 기준입니다(8.2).

"표준"은 이 저장소 안에서 기본으로 쓰는 세트라는 뜻일 뿐입니다. 벤치마크 자체는 기여가 아니며, 공개 벤치마크로는
PathBench, BARN, ROSNavBench 같은 선행 작업이 있습니다([선행연구와 연구 공백](LITERATURE_GAP.md) 1장·8.1).

## 구성

| 항목 | 값 |
|---|---|
| 생성기 | `raceplan.seed_maps` revision 1, 해상도 0.1 m ([seed 지도 생성](SEED_MAPS.md)) |
| 종류 | `offset_islands`, `staggered_windows`, `gate`, 모두 생성기 기본값(`--param` 없음) |
| 지도 seed | 종류마다 500–503(12 지도). 500–515는 v1용으로 예약 |
| 거부된 seed | 없음(세 종류 모두 500–503이 통과) |
| 주행 seed | 0, 1, 2 |
| planner | 내장 `dijkstra`, `astar`, `hybrid_astar` (사용자 planner는 suite 파일에 더해 같은 입력으로 실행) |
| 실행 설정 | `examples/suite.yaml`과 같음: inflation 0.0 m, 경로 간격 0.1 m, 잡음 초기 위치 0.01 m·조향 0.01 rad, 기준 planner `astar`, report seed 1 |
| 크기 | 12 지도 × q0 1개 × 주행 seed 3개 × 내장 planner 3종 = 108 episode (GUI 한도 16 case 이내) |

seed 규칙은 planner 결과를 보기 전에 고정했습니다. 종류마다 500부터 차례로 쓰고, 거부된 seed는 다시 뽑지 않고 기록만
합니다. 4개가 통과할 때까지만 연속으로 늘리고 515를 넘지 않습니다. 결과를 본 뒤 값·seed·종류를 바꾸지 않으며, 바꾸려면
새 seed로 v2를 만듭니다.

## 저장소에 있는 것

생성된 지도 바이트는 커밋하지 않습니다(줄 끝 변환으로 `verify`가 깨질 수 있음). 대신 아래를 커밋합니다.

- `src/raceplan/benchmark_v1.json`(패키지에 함께 설치됨): 생성기·revision·종류·값·seed 범위·거부 seed·실행 설정과, 생성되는 모든 파일(`family.json`
  포함)의 기대 sha256.
- `benchmarks/v1/suite.yaml`: 생성 폴더에 놓이는 suite 설정(명령이 같은 내용을 만들어 씀).
- `tests/test_benchmark.py`: 임시 폴더에 다시 만들어 기대 sha256과 비교하고, suite 설정이 `raceplan-suite`의 검사기로
  읽히는지 확인합니다.

## 명령

명세는 패키지에 들어 있어 어디서 실행해도 됩니다(`--spec`으로 다른 명세 지정). `pip install`판에서는 `raceplan-benchmark`로 실행합니다.

```powershell
# 입력 12개 생성 → raceplan-generate verify → 기대 sha256 대조 → suite.yaml 작성
.\.venv\Scripts\python.exe -m raceplan.benchmark --output-dir results/raw/benchmark-v1/inputs
# 출력된 명령으로 실행
.\.venv\Scripts\raceplan-suite.exe results/raw/benchmark-v1/inputs/suite.yaml --output-dir results/raw/benchmark-v1/run
# 또는 생성과 실행을 한 번에
.\.venv\Scripts\python.exe -m raceplan.benchmark --output-dir results/raw/benchmark-v1/inputs --run results/raw/benchmark-v1/run
```

`pip install -e .`로 다시 설치하면 `raceplan-benchmark`(같은 명령) 실행 파일도 생깁니다. 출력 폴더는 새 폴더여야 합니다.
종료 코드: 0 입력이 명세와 일치(그리고 `--run`이면 suite 성공), 1 불일치나 입출력 오류, 2 인자 오류. `--run`의 suite가
실패하면 suite의 종료 코드를 그대로 돌려줍니다. 불일치가 하나라도 있으면 `suite.yaml`을 쓰지 않습니다.

같은 입력을 기존 명령만으로 만들 수도 있습니다(exe 배포판은 `RacePlan.exe generate …`).

```powershell
.\.venv\Scripts\raceplan-generate.exe create offset_islands --seeds 500:503 --output-dir bench/offset_islands
.\.venv\Scripts\raceplan-generate.exe create staggered_windows --seeds 500:503 --output-dir bench/staggered_windows
.\.venv\Scripts\raceplan-generate.exe create gate --seeds 500:503 --output-dir bench/gate
.\.venv\Scripts\raceplan-generate.exe verify bench/offset_islands   # 세 폴더 모두
Copy-Item benchmarks/v1/suite.yaml bench/suite.yaml
.\.venv\Scripts\raceplan-suite.exe bench/suite.yaml --output-dir results/raw/benchmark-v1/run
```

이 경로에서는 각 `family.json`의 sha256을 `src/raceplan/benchmark_v1.json`의 `family_json_sha256`과 직접 비교합니다(`family.json`이 모든 파일의
sha256을 담고 있고 `verify`가 파일을 그것과 바이트 단위로 대조함).

## 결과표 템플릿

결과는 suite 출력의 `episodes.csv`(도달·충돌)와 `planning.csv`(계획 시간, 지도당 1회)에서 종류별로 모읍니다. 실행 환경을
함께 적습니다.

| planner | 종류 | 도달 n/N | 충돌 n/N | 계획 시간 중앙값 (ms) |
|---|---|---|---|---|
| | `offset_islands` | | | |
| | `staggered_windows` | | | |
| | `gate` | | | |

## 예시, 실행 환경 명시

2026-12-05 한 번 실행한 값입니다. 내장 3종만 싣습니다. N = 지도 4개 × 주행 seed 3개 = 12 episode, 계획 시간은 지도 4개의
중앙값(괄호는 최대)입니다.

- 실행 환경: Windows 11(10.0.26300), Intel Core Ultra 5 226V(8 논리 코어), 메모리 16 GB, Python 3.14.0, NumPy 2.5.4.
  같은 PC에서 다른 작업이 함께 돌던 상태입니다.
- 실행 시간: `--run`을 포함한 명령 전체 118 s(suite case 합계 114 s, 나머지는 생성·검증·집계). Hybrid A*의 0.1 m 지도
  계획 시간은 지도당 0.12–2.46 s였습니다(아래 표).

| planner | 종류 | 도달 n/N | 충돌 n/N | 계획 시간 중앙값 (ms) |
|---|---|---|---|---|
| `dijkstra` | `offset_islands` | 6/12 | 6/12 | 410 (824) |
| `dijkstra` | `staggered_windows` | 0/12 | 12/12 | 763 (894) |
| `dijkstra` | `gate` | 12/12 | 0/12 | 227 (271) |
| `astar` | `offset_islands` | 6/12 | 6/12 | 91 (230) |
| `astar` | `staggered_windows` | 0/12 | 12/12 | 87 (176) |
| `astar` | `gate` | 12/12 | 0/12 | 1 (17) |
| `hybrid_astar` | `offset_islands` | 9/12 | 3/12 | 336 (1342) |
| `hybrid_astar` | `staggered_windows` | 6/12 | 6/12 | 2029 (2465) |
| `hybrid_astar` | `gate` | 12/12 | 0/12 | 527 (573) |

계획 시간은 실행 환경과 부하에 따라 달라집니다. 주행 결과(도달·충돌)는 같은 입력·설정·코드면 같은 값이 나와야 합니다.

## 한계

- 지도는 생성기 기본값 3종의 12개뿐이고, 생성기의 통과 기준은 길이 있다는 보수적 증거일 뿐 난이도를 고르지 않습니다.
- 차량·추종기·잡음은 기본값 하나입니다. 다른 설정의 결과는 이 세트로 말할 수 없습니다.
- 공개된 입력이라 연구 held-out·판정·승격 횟수에는 쓸 수 없습니다. 연구를 재개하면 새 사전 등록의 개발 데이터로만 쓸 수
  있습니다.
- `seed_maps`의 revision이 바뀌면 이 명세는 거부되며(명세의 revision과 다름), 그때는 v2를 새 seed로 만듭니다.
