# hoon-harness

개인 프로젝트·과제에 복사해 넣는 Claude Code 하네스. 원본은 이 레포 한 곳, 각 프로젝트에는 사본이 들어간다.

## 설계: 두 겹 루프 + 되돌릴 수 없는 것만 막기
루프 엔지니어링의 원칙(기계가 판정하는 멈춤 조건, 작성자와 검토자 분리)을 따른다. 훅은 루프에 필요한 두 개만 둔다.

| 층 | 언제 | 무엇이 | 실패하면 |
|---|---|---|---|
| 안쪽 루프 | 파일을 고칠 때마다 | `lint_file` 훅 → 프로젝트의 `check-file.sh <파일>` | Claude가 출력을 보고 바로 고침 |
| 바깥 루프 | 응답을 끝낼 때마다 | `stop_check` 훅 → 프로젝트의 `check.sh` | 종료를 막고 최대 3번 다시 시도. 통과 뒤 바뀐 게 없으면 건너뜀 |
| 막기 | 명령 실행 전 | `settings.json` `permissions.deny` | `.env` 읽기, 강제 push, `reset --hard` 같은 되돌릴 수 없는 것만. 나머지는 Claude Code 기본 동작(물어봄)에 맡김 |
| 검토자 | 필요할 때 | 에이전트 `review`(읽기 전용), `test`(검사 작성) | 작성자와 검사·검토를 나눔 |

- deny 규칙은 `ls && git reset --hard`처럼 이어진 명령에도 적용된다. 다만 공식 문서도 밝히듯 보안 경계는 아니다(`sh -c` 같은 우회는 못 막음).
- 스킬은 아직 넣지 않는다. 같은 요청을 세 번째 쓰려는 순간에 그 작업을 스킬로 만든다.

## 쓰는 법
| 할 일 | 명령 |
|---|---|
| 프로젝트에 넣기 | `python3 ~/Desktop/hoon-harness/install.py <프로젝트 경로>` |
| 하네스를 고친 뒤 프로젝트 갱신 | 같은 명령을 다시 실행 |
| 검사 | `./check.sh` |
| 다른 PC | `gh repo clone hoon2-kim/hoon-harness ~/Desktop/hoon-harness` |

| 넣는 곳 | 처리 |
|---|---|
| `.claude/hooks/` | 훅 2개와 `VERSION`. 하네스 소유라 항상 덮어쓰고, 원본에서 빠진 옛 훅은 지움 |
| `.claude/agents/` | 에이전트 2개. 이미 있는 파일은 건드리지 않음 |
| `.claude/settings.json` | 사용자 설정은 그대로. 없는 훅 연결·deny 규칙만 추가하고, 원본에서 빠진 하네스 훅 연결은 지움. JSON이 깨져 있으면 아무것도 안 바꾸고 멈춤 |
| `.gitignore` | 훅 로그 줄 추가 |

- 넣은 뒤 Claude Code를 다시 시작한다. 프로젝트 레포에 `.claude/`를 커밋하면 과제 채점자도 같은 훅으로 재현할 수 있다.
- 팀 레포에 커밋하기 전에는 팀과 먼저 합의한다.
- 플러그인으로 모든 폴더에 켤 수도 있다(`claude plugin marketplace add hoon2-kim/hoon-harness` → `claude plugin install core@hoon-harness`). 단 플러그인은 permissions를 담지 못해 deny 규칙이 빠지고, 복사본과 함께 켜면 훅이 두 번 돈다.

## 프로젝트에 붙이는 법
두 파일 모두 프로젝트 루트에 실행 권한과 함께 둔다. 없으면 그 루프만 꺼진다. 언어 차이는 이 두 파일에만 둔다.

| 스택 | `check.sh` (응답마다) | `check-file.sh` (파일마다, `$1` = 고친 파일) |
|---|---|---|
| NestJS | `npx tsc --noEmit && npm run lint && npx jest --onlyChanged` | `case "$1" in *.ts) npx eslint --fix "$1" ;; esac` |
| Spring | `./gradlew check -q` | 파일 단위 lint가 번거로우니 두지 않고 check.sh에 맡김 |
| Python | `ruff check . && pytest -q` | `case "$1" in *.py) ruff check --fix "$1" && ruff format "$1" ;; esac` |

## 키우는 규칙
- 같은 실수가 두 번 나오면 둘 곳을 고른다: 늘 지킬 규칙 → CLAUDE.md, 절차 → 스킬, 기계로 확인할 것 → check.sh·check-file.sh, 되돌릴 수 없는 명령 → deny.
- 훅을 바꾸면 `plugins/core/tests/test_hooks.py`에, 설치 방식을 바꾸면 `tests/test_install.py`에 사례를 먼저 넣고 실패를 확인한다.
- 바꾸면 `plugin.json`의 version을 올린다.

## 다음 후보 (필요해지면)
| 후보 | 언제 |
|---|---|
| 스킬 | 같은 요청을 세 번째 쓸 때 |
| 진행 상태 파일(예: `PROGRESS.md`) | 여러 세션에 걸친 긴 작업을 시작할 때. 모델은 잊어도 레포는 기억한다 |
| 샌드박스(`sandbox.enabled`) | 셸 명령의 쓰기를 프로젝트 안으로 묶고 싶을 때 |
