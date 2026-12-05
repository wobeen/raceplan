# 릴리스 절차

RacePlan은 두 가지로 배포합니다. PyPI 패키지(`pip install raceplan`)와 Windows용 `RacePlan.exe` zip입니다.
PyPI 업로드는 `.github/workflows/release.yml`을 손으로 실행할 때만 일어납니다. CI(`ci.yml`)의 `package` 작업은
빌드·`twine check`·wheel 설치 확인만 하고 업로드하지 않습니다.

## 1. PyPI Trusted Publisher 등록 (처음 한 번)

토큰 없이 GitHub Actions의 OIDC로 업로드합니다. 프로젝트가 아직 PyPI에 없으므로 "pending publisher"로 등록합니다.

1. https://pypi.org 에 계정을 만들고 2단계 인증을 켭니다.
2. Account settings → Publishing → "Add a new pending publisher"에서 GitHub를 고르고 다음을 입력합니다.
   - PyPI Project Name: `raceplan`
   - Owner: `wobeen`
   - Repository name: `raceplan`
   - Workflow name: `release.yml`
   - Environment name: `pypi`
3. TestPyPI(https://test.pypi.org)에도 별도 계정을 만들고 같은 값으로 등록하되 Environment name은 `testpypi`로 합니다.
4. GitHub 저장소 Settings → Environments에서 `pypi`와 `testpypi` 환경을 만듭니다. `pypi`에는
   "Required reviewers"를 걸어 두면 실수로 올리는 것을 막을 수 있습니다.

첫 업로드가 성공하면 pending publisher는 일반 publisher가 되고 PyPI에 프로젝트가 생깁니다.

## 2. 워크플로 실행 (TestPyPI 먼저)

1. GitHub → Actions → "Release (PyPI)" → "Run workflow".
2. `ref`: 배포할 태그(예: `v0.3.0`, PyPI 준비가 들어간 첫 태그). 비우면 가장 최근 태그를 씁니다.
3. `testpypi`: 기본값 체크(TestPyPI). 먼저 TestPyPI로 올리고 확인합니다.

   ```powershell
   python -m venv $env:TEMP\rp-test
   & $env:TEMP\rp-test\Scripts\python.exe -m pip install --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ raceplan
   & $env:TEMP\rp-test\Scripts\raceplan-gui.exe --help
   ```

4. 문제가 없으면 같은 태그로 `testpypi` 체크를 끄고 다시 실행해 PyPI에 올립니다.

PyPI와 TestPyPI는 같은 버전을 다시 올릴 수 없습니다. 실패한 버전을 고치려면 버전을 올립니다.

로컬에서 미리 확인하려면:

```powershell
uv build --out-dir dist
uvx twine check --strict dist/*
```

## 3. 버전 올리기 점검표

- [ ] `pyproject.toml`의 `version`
- [ ] `src/raceplan/__init__.py`의 `__version__`
- [ ] `uv lock`으로 `uv.lock` 갱신
- [ ] `CHANGELOG.md`에 새 버전 항목
- [ ] `SECURITY.md`의 지원 버전 표
- [ ] 커밋 후 `vX.Y.Z` 태그를 만들고 push (`git tag vX.Y.Z` → `git push origin vX.Y.Z`)
- [ ] CI 통과 확인 후 위 2단계로 PyPI 배포

## 4. Windows `RacePlan.exe` 배포

exe 빌드·zip·SHA-256·GitHub Release 첨부 절차는 [WINDOWS_EXE.md](WINDOWS_EXE.md)를 따릅니다.
CI의 `exe` 작업이 만든 `RacePlan-windows-x64` 아티팩트를 쓸 수도 있습니다.
