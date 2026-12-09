# hoon-harness

어느 언어·프로젝트에서나 켜는 개인 Claude Code 하네스 마켓플레이스.

| 플러그인 | 하는 일 |
|---|---|
| `core` | 삭제·강제 push·`.env` 읽기 차단, 설치 기록, `check.sh` 실패 시 응답 종료 막기, 서브에이전트 4개(plan·test·review·record) |

## 쓰는 법
| 할 일 | 명령 |
|---|---|
| 마켓플레이스 등록 | `claude plugin marketplace add hoon2-kim/hoon-harness` |
| 설치(모든 프로젝트) | `claude plugin install core@hoon-harness` |
| 고친 뒤 받기 | `claude plugin marketplace update hoon-harness` → 세션에서 `/reload-plugins` |
| 검사 | `./check.sh` |

## 프로젝트에 붙이는 법
프로젝트 루트에 `check.sh`(실행 권한)를 두면 Stop 훅이 응답 끝마다 돌린다. 언어 차이는 이 파일에만 둔다.

| 스택 | `check.sh` 예시 |
|---|---|
| NestJS | `npx tsc --noEmit && npm run lint && npx jest --onlyChanged` |
| Spring | `./gradlew check -q` |
| Python | `ruff check . && pytest -q` |

## 키우는 규칙
- 같은 실수가 두 번 나오면 둘 곳을 고른다: 늘 지킬 규칙 → CLAUDE.md, 절차 → 스킬, 꼭 막을 것 → 훅, 권한 → settings.
- 훅을 늘리면 `plugins/core/tests/test_hooks.py`에 사례를 먼저 넣고 실패를 확인한다.
- 바꾸면 `plugin.json`의 version을 올린다.
