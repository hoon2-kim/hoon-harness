# core

언어와 상관없이 Claude Code 작업에 두 겹 검사 루프를 거는 하네스 본체. 검증한 버전의 폴더를 필요한 세션에만 플러그인으로 불러 쓴다.

| 파일 | 하는 일 |
|---|---|
| `scripts/lint_file.py` | PostToolUse(Edit·Write·MultiEdit). 프로젝트에 `check-file.sh`가 있으면 고친 파일 하나를 검사하고, 실패하면 exit 2로 Claude에게 출력을 보여 준다. 실행 불가·시간 초과는 exit 0과 `systemMessage`·`additionalContext`로 미검증을 알린다 |
| `scripts/stop_check.py` | Stop. 프로젝트에 `check.sh`가 있으면 응답을 끝낼 때마다 돌린다(캐시 없음). 실패하면 `stop_hook_active`가 false일 때만 종료를 막는다. true면 다시 검사하고 실패가 남아도 막지 않고 `systemMessage`로 알린다. 실행 불가·시간 초과도 막지 않고 미검증으로 알린다 |
| `scripts/check_runner.py` | 두 훅의 공용 실행기. 이벤트에 연결하지 않는다. 검사를 새 프로세스 그룹으로 돌려 시간 초과 때 자식까지 끝내고, 출력은 읽는 동안 끝 6,000바이트만 남긴다 |
| `permissions.json` | 되돌릴 수 없는 명령의 `deny`와 패키지 설치의 `ask` 규칙. 플러그인을 불러오는 것만으로는 적용되지 않아 `--settings`로 함께 넘긴다 |
| `skills/spec/` | `/core:spec`: 요청 범위에 맞춰 아이디어 탐색·PRD 초안(답변만) 또는 구현 명세(기본 `docs/changes/<change-id>/SPEC.md`, 필요할 때만 같은 폴더의 `TASKS.md`. 진행 중인 `docs/SPEC.md`·`docs/TASKS.md`는 그 자리에서). `template.md`(SPEC 양식, `${CLAUDE_SKILL_DIR}`로 참조) |
| `skills/next/SKILL.md` | `/core:next`: 지정한 이슈·요청문·명세(없으면 진행 중인 변경 하나)에서 동작 하나를 테스트 먼저 끝내고, 필수 검증을 마쳤을 때만 완료. 변경을 끝낼 때 원본과 관련 구현·테스트 전체를 `core:review`에 넘김 |
| `agents/review.md`, `agents/test.md` | `core:review`: 읽기 전용 검토자(넘겨받은 원본과 대조), `core:test`: 검사 작성자 |
| `hooks/hooks.json` | 훅 연결. 플러그인을 불러온 세션에서 위 두 스크립트를 부른다 |

## 전제
- 훅 스크립트는 `python3`로 돈다.
- 상태 파일·로그 파일을 쓰지 않고 Git도 부르지 않는다. 0.8 이하가 남긴 `.claude/stop-retry.json`·`stop-pass.txt`는 읽지도 지우지도 않으니 필요 없으면 직접 지운다. 검사 출력은 Claude에게 전달되어 세션 기록(`~/.claude/projects/`)에 남는다.
- 시간 제한: 내부 제한(Stop 540초, lint 45초)이 훅 timeout(`hooks.json`의 600초·60초, Claude Code 기본값도 600초)보다 먼저 끝나 하위 프로세스를 정리하고 알릴 여유를 둔다. 예전 복사 설치본의 연결에 더 짧은 timeout을 직접 넣었다면 그 값이 먼저 걸려 알림 없이 출력이 버려질 수 있다.
- 훅이 검사를 기다리는 중에 종료 신호(SIGTERM·SIGINT·SIGHUP)를 받으면 시간 초과와 같은 방식으로 검사와 그 자식을 정리하고(최대 약 2초) 같은 신호로 끝난다. 통과로 처리하지 않는다.
- 정리하지 못하는 경우: 훅이 SIGKILL로 끝날 때, 검사가 `setsid` 등으로 프로세스 그룹을 벗어나 띄운 자식, 검사가 정상 종료한 뒤 남겨 둔 백그라운드 프로세스.

## 쓰는 법
| 할 일 | 명령 |
|---|---|
| 이 세션에만 켜기 | `claude --plugin-dir "$CORE" --settings "$CORE/permissions.json"` (`CORE`는 고정 버전 폴더. 준비 방법은 레포 루트 README) |
| 형식·훅 검사 | `./plugins/core/check.sh` (Claude CLI의 형식 검증 포함) |
