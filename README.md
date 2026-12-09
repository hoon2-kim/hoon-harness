# hoon-harness

개인 프로젝트·과제에 복사해 넣는 Claude Code 하네스. 원본은 이 레포 한 곳, 각 프로젝트에는 사본이 들어간다.

| 담긴 것 | 하는 일 |
|---|---|
| `plugins/core` | 삭제·강제 push·`.env` 읽기 차단, 설치 기록, `check.sh` 실패 시 응답 종료 막기, 서브에이전트 4개(plan·test·review·record) |

## 쓰는 법
| 할 일 | 명령 |
|---|---|
| 프로젝트에 넣기 | `python3 ~/Desktop/hoon-harness/install.py <프로젝트 경로>` |
| 하네스를 고친 뒤 프로젝트 갱신 | 같은 명령을 다시 실행 (훅 스크립트만 덮어씀) |
| 검사 | `./check.sh` |
| 다른 PC | `gh repo clone hoon2-kim/hoon-harness ~/Desktop/hoon-harness` |

| 넣는 곳 | 처리 |
|---|---|
| `.claude/hooks/` | 훅 스크립트 4개와 `VERSION`. 항상 덮어씀 |
| `.claude/agents/` | 에이전트 4개. 이미 있는 파일은 건드리지 않음 |
| `.claude/settings.json` | 기존 내용은 그대로 두고 없는 훅 연결만 추가. JSON이 깨져 있으면 아무것도 안 바꾸고 멈춤 |
| `.gitignore` | 훅 로그 줄 추가 |

- 넣은 뒤 Claude Code를 다시 시작한다. 프로젝트 레포에 `.claude/`를 커밋하면 과제 채점자도 같은 훅으로 재현할 수 있다.
- 팀 레포에 커밋하기 전에는 팀과 먼저 합의한다.
- 모든 폴더에 켜고 싶으면 플러그인으로도 쓸 수 있다: `claude plugin marketplace add hoon2-kim/hoon-harness` → `claude plugin install core@hoon-harness` (복사본과 함께 켜면 훅이 두 번 돈다).

## 프로젝트에 붙이는 법
프로젝트 루트에 `check.sh`(실행 권한)를 두면 Stop 훅이 응답 끝마다 돌린다. 언어 차이는 이 파일에만 둔다.

| 스택 | `check.sh` 예시 |
|---|---|
| NestJS | `npx tsc --noEmit && npm run lint && npx jest --onlyChanged` |
| Spring | `./gradlew check -q` |
| Python | `ruff check . && pytest -q` |

## 키우는 규칙
- 같은 실수가 두 번 나오면 둘 곳을 고른다: 늘 지킬 규칙 → CLAUDE.md, 절차 → 스킬, 꼭 막을 것 → 훅, 권한 → settings.
- 훅을 늘리면 `plugins/core/tests/test_hooks.py`에, 설치 방식을 바꾸면 `tests/test_install.py`에 사례를 먼저 넣고 실패를 확인한다.
- 바꾸면 `plugin.json`의 version을 올린다.
