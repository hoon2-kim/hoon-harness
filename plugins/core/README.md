# core

언어와 상관없이 Claude Code 작업에 두 겹 검사 루프를 거는 하네스 본체. 보통은 레포 루트의 `install.py`로 프로젝트에 복사해 쓴다.

| 파일 | 하는 일 |
|---|---|
| `scripts/lint_file.py` | PostToolUse(Edit·Write·MultiEdit). 프로젝트에 `check-file.sh`가 있으면 고친 파일 하나를 검사하고, 실패하면 exit 2로 Claude에게 출력을 보여 준다 |
| `scripts/stop_check.py` | Stop. 프로젝트에 `check.sh`가 있으면 응답을 끝내기 전에 돌린다. 실패하면 종료를 막고 같은 응답에서 3번까지 다시 시도하게 한다. git 레포에서 마지막 통과 뒤 파일이 바뀌지 않았으면 건너뛴다 |
| `permissions.json` | 되돌릴 수 없는 명령의 deny 규칙. install.py가 프로젝트 `settings.json`에 합친다 |
| `skills/spec/` | `/spec`: 인터뷰 → `docs/SPEC.md`·`docs/TASKS.md`. `template.md`(SPEC 양식), `coverage.py`(요구사항 ID → 테스트 대응 검사) |
| `skills/next/SKILL.md` | `/next`: TASKS.md의 첫 미완료 작업 하나를 테스트 먼저 끝내고 체크 |
| `agents/review.md`, `agents/test.md` | 읽기 전용 검토자(SPEC.md와 대조), 검사 작성자 |
| `hooks/hooks.json` | 훅 연결의 원본. install.py가 경로만 바꿔 `settings.json`에 넣는다 |

## 전제
- 훅 스크립트는 `python3`로 돈다.
- 상태 파일은 프로젝트의 `.claude/`에 쓴다: `stop-retry.json`(재시도 횟수), `stop-pass.txt`(마지막 통과 지문). 로그 파일은 따로 쓰지 않는다. 검사 출력은 Claude에게 그대로 전달되어 세션 기록(`~/.claude/projects/`)에 남는다.

## 쓰는 법
| 할 일 | 명령 |
|---|---|
| 프로젝트에 넣기 | `python3 install.py <프로젝트>` (레포 루트에서) |
| 이 세션에만 플러그인으로 켜기 | `claude --plugin-dir ./plugins/core` (deny 규칙은 빠짐) |
| 형식·훅 검사 | `./plugins/core/check.sh` |
