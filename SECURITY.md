# 보안 정책 (Security Policy)

## 지원 버전

| 버전 | 보안 수정 |
|---|---|
| 0.4.x | 예 |
| 0.3.x 이하 | 아니요(0.4.x 최신으로 올려 주세요) |

## 보안 모델

RacePlan은 한 사람이 자기 PC에서 쓰는 로컬 도구입니다. 알아 두어야 할 것은 다음과 같습니다.

- **사용자 플래너 파일은 그대로 실행됩니다.** 비교·watch에 넣은 플래너 파일의 코드는 내 PC에서 내 권한으로 실행됩니다.
  파일·네트워크 접근을 막는 샌드박스는 없습니다. 신뢰하는 파일만 쓰세요.
  - 탐색기(`raceplan-gui`, `RacePlan.exe`)와 `raceplan-watch`가 시작한 실행은 별도 프로세스와 시간 제한 안에서 돕니다.
    탐색기 API는 실행 전에 명시적인 신뢰 확인(`trust_user_code: true`)을 요구하고, `raceplan-watch`는 명령줄에 파일을 적는
    것을 신뢰 확인으로 봅니다.
  - `raceplan-workflow --custom-planner` 같은 CLI로 직접 돌리면 플래너는 그 명령 프로세스 안에서 실행되고, 강제 시간 제한이 없습니다.
- **탐색기 서버는 `127.0.0.1`에만 열립니다.** 실행을 시작하는 요청(POST)에는 같은 출처(Origin), 세션 토큰 헤더, JSON 본문이
  모두 맞아야 합니다. 토큰은 탐색기를 연 명령이 출력하는 주소의 `#token=…`로 전달되고, 페이지는 그것을 이 출처의 브라우저
  localStorage에 보관합니다. 페이지 HTML이나 API 응답에는 토큰이 없습니다.
- **탐색기 편집기 패널은 파일을 씁니다.** 열기·저장·새 파일 요청도 위와 같이 토큰·Origin이 필요하고, `--no-run`이면 꺼집니다.
  이 PC의 `.py` 파일만 다루며 UNC 경로(네트워크 공유), 그 자체가 심볼릭 링크·재분석 지점인 파일(상위 폴더 링크는 따라간 실제 경로로
  검사), RacePlan 자체 소스·exe 폴더는 거부합니다. 문자로 연결한 네트워크 드라이브는 막지 않습니다. 저장은 처음 읽은 내용의
  sha256이 지금 파일과 같을 때만 원자적으로 바꿉니다. 다른
  프로그램이 그 확인과 교체 사이의 짧은 틈에 쓴 내용은 덮일 수 있고, Windows ACL은 복사하지 않습니다.
- **같은 계정으로 도는 다른 프로세스는 막지 않습니다.** 그런 프로세스는 이미 같은 파일을 직접 읽고 쓸 수 있고, 토큰도 읽을 수 있습니다.
- **저장 결과 읽기(GET)는 토큰이 필요 없습니다.** 같은 PC의 다른 프로그램은 탐색기가 열려 있는 동안 저장 결과를 읽을 수 있습니다.
- **Windows에서는 탐색기·watch가 시작한 실행마다 Job Object로 묶어** 취소·시간 초과·종료 시 플래너가 띄운 하위 프로세스까지
  멈춥니다.
- **`RacePlan.exe`는 코드 서명이 없습니다.** Release의 `.sha256`으로 해시를 확인하고, 두 파일 모두 이 저장소의 Release에서 받으세요.

## 취약점 제보

공개 이슈에 올리지 마시고, GitHub의 비공개 제보를 써 주세요:
저장소 **Security** 탭 → **Report a vulnerability**
(<https://github.com/wobeen/raceplan/security/advisories/new>).

받으면 7일 안에 확인 답을 드리고, 수정 계획과 일정을 함께 알려 드립니다. 수정이 나가면 제보자와 상의해 공개합니다.

Please report vulnerabilities privately through GitHub's "Report a vulnerability" (Security tab), not in public issues.
