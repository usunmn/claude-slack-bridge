# claude-slack-bridge (한국어)

슬랙에서 [Claude Code](https://docs.claude.com/en/docs/claude-code/overview)와 대화하는 브릿지예요.

봇 하나로 여러 프로젝트를 다룹니다. 채널마다 내 PC의 폴더를 하나씩 짝지어 두면,
그 채널에서 봇을 부를 때 Claude Code가 그 폴더(`CLAUDE.md`, 메모리, 파일 포함)를 기준으로 답해요.

- **스레드 1개 = Claude 세션 1개**: 같은 스레드에서 이어 물으면 앞 대화를 기억하고, 새 스레드는 처음부터예요.
- **처음만 @봇 으로 부르면** 그 스레드에서는 부르지 않아도 계속 대화해요.
- **주인 말만 들음**: `owner_ids`에 적은 사람에게만 답하고, 비어 있으면 아무에게도 답하지 않아요.
- **채널별 권한**: `read`(읽기 전용) / `edit`(파일 수정) / `full`(명령 실행·MCP 포함 전체)
- **외부 서버 필요 없음**: Socket Mode라서 내 PC에서 슬랙으로 연결만 하면 돼요.
- 기존 스레드(예: `notify.py`로 보낸 알림)에서 봇을 부르면 그 스레드의 앞 내용을 맥락으로 넘겨요.

## 준비물

- 로그인된 Claude Code CLI (`claude`가 PATH에 있거나 `claude_path` 설정)
- Python 3.10 이상 + [uv](https://docs.astral.sh/uv/) (또는 `pip install -r requirements.txt`)
- 앱을 설치할 수 있는 슬랙 워크스페이스
- PC가 켜져 있어야 함 (Claude Code가 내 PC에서 돌아감)

## 설치

1. <https://api.slack.com/apps> → *Create New App* → *From a manifest* → 워크스페이스 선택 → [`slack-manifest.json`](slack-manifest.json) 붙여넣기
2. *Install App*으로 설치 → **Bot User OAuth Token**(`xoxb-…`) 복사
3. *Basic Information* → *App-Level Tokens* → `connections:write` 범위로 토큰 생성 → `xapp-…` 복사
4. 토큰을 환경변수로 저장 (`SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN`). 설정 파일에 적거나 git에 올리지 마세요
5. 쓸 채널마다 `/invite @Claude Bridge`
6. `config.example.json`을 `config.json`으로 복사하고 `owner_ids`(내 슬랙 멤버 ID, `U…`)와 `channels`(채널 ID `C…` → 폴더)를 채움
7. `uv run bridge.py` 실행 → 채널에서 `@Claude Bridge 이 프로젝트 뭐야?`

설정 항목과 권한 단계는 [README.md](README.md)의 표를 보세요.

> **보안 주의**: `full` 권한이면 슬랙 계정이 곧 이 PC의 열쇠가 돼요. `owner_ids`는 최소로, 채널은 비공개로,
> 슬랙 계정에는 2단계 인증을 켜 두세요. 처음엔 `read`로 시작하는 걸 권해요.

## 계속 켜 두기

- **Windows**: 작업 스케줄러에 로그온 시 `start.ps1` 실행으로 등록 (`conhost.exe --headless pwsh.exe -NoProfile -ExecutionPolicy Bypass -File start.ps1`이면 창이 안 뜸). 꺼지면 30초 뒤 다시 켜고, 두 개가 동시에 뜨지 않아요
- **macOS / Linux**: `start.sh`를 launchd, `systemd --user`, cron `@reboot` 등으로 실행

## 슬랙 대화를 터미널에서 이어 가기

`threads.json`에 스레드별 세션 ID가 있어요. 그 프로젝트 폴더에서 `claude --resume <세션ID>`를 실행하면 돼요.
