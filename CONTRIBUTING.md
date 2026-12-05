# 기여 안내 (Contributing)

RacePlan에 관심을 가져 주셔서 고맙습니다. 이슈와 PR 모두 한국어나 영어로 쓰면 됩니다.
Issues and pull requests are welcome in Korean or English.

## 무엇을 기여할 수 있나

- **버그 제보**: [이슈 템플릿](https://github.com/wobeen/raceplan/issues/new/choose)의 "버그"를 씁니다. RacePlan 버전(또는 커밋),
  OS, 실행 방법(Python 설치판·`RacePlan.exe`), 재현 명령과 가능하면 결과 폴더의 `workflow.json`·`comparison_manifest.json`을 붙입니다.
- **기능 제안**: "기능 제안" 템플릿으로 먼저 이야기한 뒤 PR을 보내 주세요.
- **사용자 플래너 공유**: 플래너는 RacePlan을 고치지 않아도 붙일 수 있습니다([examples/my_planner.py](examples/my_planner.py)).
  기본 플래너로 넣으려면 [승격 기준](docs/FEATURE_SCOPE.md)(서로 독립인 held-out 평가 통과 등)을 거쳐야 합니다.
- **문서**: 오타·설명 보완, 영어 번역.

## 개발 환경

Python 3.11 이상. 잠긴 의존성으로 설치하고 테스트합니다.

```powershell
uv sync --locked --extra dev
uv run --locked --extra dev python -m pytest -q
```

`uv` 없이: `python -m venv .venv` 후 `.\.venv\Scripts\python.exe -m pip install -e ".[dev]"`,
`.\.venv\Scripts\python.exe -m pytest -q`. CI는 Windows(3.13)·Ubuntu(3.11·3.13)에서 같은 테스트를 돌립니다.
릴리스(PyPI·`RacePlan.exe`) 절차는 [docs/RELEASING.md](docs/RELEASING.md)를 봅니다.

테스트 전제와 알려진 문제:

- 전체 git 이력이 있는 clone이어야 합니다(일부 연구 runner 테스트가 이전 커밋을 읽습니다). 얕은 clone이나 소스 zip에서는 실패합니다.
- Windows에서는 저장소를 짧은 경로에 두세요. 경로가 길면 `tests/test_leadin_rescue.py`의 run audit 테스트가 MAX_PATH(260자)로
  실패합니다. 이 테스트는 부하가 클 때 간헐 실패하기도 합니다.

Windows exe 빌드는 [docs/WINDOWS_EXE.md](docs/WINDOWS_EXE.md)의 "빌드" 절을 봅니다.

탐색기 편집기 패널의 CodeMirror 번들(`src/raceplan/gui/static/vendor/`)은 빌드한 파일을 커밋해 둡니다. 패키지 버전을 바꿀 때만
Node.js로 다시 만들고, `codemirror.js`·`codemirror.LICENSES.txt`·`codemirror.manifest.json`을 함께 커밋합니다.

```powershell
cd packaging/editor; npm ci; node build.mjs
```

## PR 규칙

- 한 PR은 한 가지 변경. 동작이 바뀌면 테스트를 추가·수정하고, 사용자에게 보이는 변경은 README와
  [CHANGELOG](CHANGELOG.md)의 `Unreleased`에 적습니다.
- PR 전에 전체 테스트를 통과시킵니다. CI가 초록이어야 병합합니다.
- 새 의존성은 꼭 필요할 때만 추가합니다(현재 런타임 의존성은 NumPy, Pillow, PyYAML).

## 건드리지 않는 파일

연구 결과의 재현과 감사를 위해 아래는 고치지 않습니다. 고쳐야 할 이유가 있으면 이슈로 먼저 이야기해 주세요.

- `results/analysis/` 아래 저장 결과. 기록된 sha256과 바이트가 맞아야 합니다(`.gitattributes`가 줄 끝을 고정합니다).
- 날짜가 붙은 연구 runner(`results/*_development.py`, `results/*_holdout.py` 등)와 그 runner가 해시로 참조하는 플러그인.
  실행 기록의 `source_sha256`이 이 파일들을 가리킵니다.

## 연구 기여

결과로 판단하는 연구(후보 플래너 개발·평가)는 사전 등록 → 독립 검토 → 1회 실행 → 결과 커밋 절차를 따릅니다
([연구 절차](docs/COMMIT_PLAN.md), [결과 폴더 규칙](results/README.md)). 현재 연구 트랙은 보류 중이고 재개 조건은
[ROADMAP](docs/ROADMAP.md) C절에 있습니다.

## 라이선스

기여한 코드는 저장소와 같은 [MIT 라이선스](LICENSE)로 배포됩니다.
