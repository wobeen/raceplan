# 결과 폴더

`raceplan-workflow`는 한 시나리오의 비교·분석·PNG를, `raceplan-suite`는 여러
시나리오의 개별 결과와 집계를 저장한다. `raceplan-report`는 저장된 결과에서 공유용
HTML과 대표 PNG를 만든다. 실행 예시는 [프로젝트 README](../README.md)를 참고한다.

| 위치·파일 | 내용 |
|---|---|
| `raw/<실행>/` | workflow/suite 상태, episode·경로·전체 궤적 CSV, manifest, 분석, PNG. 예전 실행은 `raw/` 바로 아래에도 보관 |
| `reports/<리포트>/` | 공유할 `index.html`, `images/`, `provenance.json` |
| `analysis/`, `figures/` | Git에 선별해 기록한 연구 요약·그림. 상세 시계열과 일부 중간 결과는 Git 제외 |
| `packages/` | 별도로 만든 재현용 보관본. Git 제외 |

## 공유와 백업

공유할 때는 HTML 리포트 폴더 전체를 복사한다. `index.html`을 열면 로컬 PNG와
provenance가 상대경로로 연결된다. provenance에는 생성 당시 입력과 소스의 경로·hash가
포함된다. 저장 결과에서 리포트를 다시 생성하려면 원본 요약·경로·궤적·분석과 manifest가
참조하는 지도 YAML·이미지가 필요하다.

`raw/`, `reports/`, `packages/`, 일부 상세 시계열·중간 결과는 로컬 산출물이며 Git에서
제외한다. Git에는 코드·입력 예제·문서와 선별한 연구 요약을 기록한다. 실험을 보존하려면
summary와 companion 파일, 상태·manifest·분석, 사용한 설정·지도·시나리오·custom 소스,
Git 커밋과 `uv.lock`을 함께 백업한다. 외부 입력과 로컬 소스 수정본도 백업에 포함하고,
manifest의 경로와 hash로 원본 일치를 확인한다. 실행이나 리포트 생성마다 새 출력 폴더를 쓴다.

봉인한 실행은 `protocol.json`, `seal.json`, 실행 전 설계와 당시 소스·입력, 원시 결과 및
검증 기록을 함께 보존한다. 원본은 읽기 전용으로 취급하고 정정은 별도 파일에 남긴다.
재현에는 당시 소스·입력과 기록된 실행 환경을 사용하며 이미 실행한 봉인 폴더는 재사용하지
않는다. [holdout 봉인·정정 기록](../docs/TURN_AWARE_HOLDOUT.md)을 참고한다.

## 봉인 실행 필수 기록과 held-out 지도 (2026-11-24, 정책 v2. 2026-12-03 main 반영)

- `protocol.json` 필수 필드: 실행 커밋과 추적 파일 dirty 여부, 사전 등록 커밋, `uv.lock`
  SHA-256, Python·OS 버전, 저장소 기준 POSIX 상대경로의 source/input hash, 판정 규칙.
- 기록된 해시는 Windows checkout 바이트(CRLF)로 계산됐다. 봉인 해시 검증·재현은 CRLF checkout(Windows 기본, 또는
  `git -c core.autocrlf=true clone`)에서 한다. `.gitattributes`는 `results/analysis/**`만 CRLF로 고정한다(2026-12-03). 그 전에
  LF로 받은 clone은 다시 checkout해야 그 폴더의 바이트가 맞는다.
- held-out 지도는 사전 커밋한 생성기와 seed 범위로 절차 생성하거나 제3자가 설계한다.
  저자가 결과를 본 뒤 손으로 그리지 않는다. 개발에 쓴 생성기 seed와 범위가 겹치지 않는다.
- 신규성 검사는 exact hash와 근사 중복을 함께 본다. 근사 중복은 같은 격자 크기에서
  점유 셀 IoU 0.9 이상, 또는 같은 지도에서 시작·목표가 각각 0.5m 이내인 query다.
- 비교 대상 인벤토리는 Git에 커밋된 파일만 쓴다(ignore된 raw 제외). 실행 후 커밋하는 자기
  공유 사본은 이력에서 제외한다.
- 후보의 내부 판단(채택·거부 등)은 결과와 함께 저장하거나, 사후 재계획 감사라면 저장된 경로
  전체와 일치하는지 확인한다.
- `verify_seal`류 검사가 live `src` 전체를 보는 봉인은 이후 src 변경 뒤 불일치가 정상이다.
  재현은 기록된 실행 커밋을 checkout해서 한다.
- 노출된 evaluation은 개발 데이터로는 쓸 수 있지만 미사용 평가로 다시 쓰지 않는다.

## 보관된 연구 결과

| 묶음 | 상태 |
|---|---|
| custom_planner_20261103_reviewed | 사용자 플래너 연결 검증 |
| turn_aware_20261103 | 방향 비용 후보 데모 개발 비교 |
| turn_aware_holdout_20261103 | 신규 split 120건. 후보 일반 개선 근거 부족 |
| turn_aware_holdout_20261103_correction_v2 | query 숫자형 identity 사후 정정 |
| sharp_turn_development_20261105 | 공개 validation 60건. 급회전 제곱 비용도 도달률 회귀로 중단 |
| smoothing_development_20261123 | 공개 validation 48건. A* 후처리 목표0.30 개발 선택 (held-out은 아래 행) |
| smoothing_holdout_20261123 | 신규 6지도 봉인 평가 180건. 사전 판정 통과, query 단위 A* 실패 11개 중 5개 복구(무회귀 근거 1 query) |
| leadin_rescue_development_20261124 | 정책 v2 첫 개발 비교 360건. 구제 경로 3 query 모두 주행 충돌, 선택 없음 |
| margin_rescue_development_20261125 | 정책 v2 두 번째 개발 비교 432건(절차 생성 seed 1000–1011). 여유 상향 선택 없음 |
| leadin_holdout_20261125 | 정책 v2 첫 held-out 288건(seed 2000–2107 소진). leadin_rescue_k3 불지지(순증 +2 < 4) |
| failure_rule_development_20261202 | 조향 스텝 ①, 노출 68 query 360 단위(새 주행 없음). 주행 전 기하량 규칙 `selected`(LOMO BA 0.902 vs planner 기준 0.645). 규칙은 경로 국소 여유 지름 `bottleneck_w` 중심(통로 폭 아님) |
| failure_rule_holdout_20261202 | 조향 스텝 ② held-out, seed 2108–2185 신규 지도 24개·47 query·episode 564(주행 seed 51–53). 예측을 주행 전 커밋(`predict/`)하고 replay로 주행(`drive/`). (a) `supported`: 본 planner BA 0.967 vs 기준 0.765. (b) 팽창 A* `confirmed`: 정밀도 0.976 |
| corridor_rule_holdout_20261202 | 조향 스텝 ③′, 벽-틈 family(0.1 m, 틈 0.4/0.5/0.7 m) seed 2186–2209 지도 24개·48 query·episode 576(주행 seed 61–63). (a) 임계 아래 실패 `supported` 0.833. (b) 1.61 W 통로 임계 위 도달 정밀도 0.412 `refuted`(대조군 0.526) |
| resolution_rule_holdout_20261202 | 조향 S2, 스텝 ② 생성기를 0.1 m로만 래스터화, seed 2210–2386 스캔 지도 24개·48 query·episode 576(주행 seed 71–73). 1차 임계 위 도달 정밀도 0.623 `refuted`(팽창 A* 단독 0.542). 2차 팽창 A* footprint 0 군 0.30 대 양수 군 0.71 `confirmed`(family 조건 충족) |
| footprint_rule_development_20261203 | 조향 S3-D, 노출 ②·③′·S2의 팽창 A* 127 단위(지도 64, cluster 60)로 기준 L2 로지스틱 대 + footprint 접촉을 cluster 제외 Brier로 비교. gain 0.0009 `not_selected`(기준 0.02), S2 지도 gain −0.004. 새 계획·주행 없음 |
| recovery_* | 회복 버전별 비교. 기본 CLI와 별도 |
| obstacle_guard_20261013 | 충돌 감소와 도달 악화 기록 |
| corridor_width_* / research_* | 과거 통로·비용 후보 연구 |

날짜별 Python 스크립트는 연구 재현용으로 보존한다. 위치와 내용을 바꾸면 저장된
source hash 검증에 영향을 주므로 그대로 유지한다. 이미 노출된 evaluation은
새 후보의 미사용 평가로 재사용하지 않는다.

과거 결과 안내 전문은 [보관 문서](../docs/archive/results_README.before_cleanup_20261104.md),
기능 상태는 [기능 범위](../docs/FEATURE_SCOPE.md)를 참고한다.
