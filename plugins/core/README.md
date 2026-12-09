# core

언어와 상관없이 Claude Code 작업에 안전장치와 검사 루프를 거는 플러그인이다.

## 무엇을 하나
| 구성 | 하는 일 |
|---|---|
| 삭제 차단 훅 | `rm`, `rmdir`, `unlink`, `find -delete`, `git clean`, `git rm`(--cached 제외)을 막는다 |
| 권한 규칙 훅 | 아래 권한 표를 훅으로 건다 |
| 설치 기록 훅 | pip·npm·brew 등 설치 명령을 막지 않고 `.claude/danger-log.txt`에 남긴다 |
| 검사 훅(Stop) | 프로젝트에 `check.sh`가 있으면 응답을 끝내기 전에 돌린다. 실패하면 종료를 막고, 같은 응답에서 3번까지 다시 시도하게 한다. git 레포에서 마지막 통과 뒤 파일이 바뀌지 않았으면 건너뛴다 |
| 서브에이전트 4개 | plan(기획), test(검사), review(검토), record(기록) |

## 권한 규칙 (훅으로 옮긴 것)
플러그인은 `permissions` 설정을 담을 수 없다. 그래서 같은 규칙을 PreToolUse 훅의 결정으로 낸다.

| 결정 | 대상 |
|---|---|
| 막음 | `.env` 읽기(Read, Bash 인자), `git push --force`·`-f`·`+refspec`·`:refspec`·`--mirror`·`--delete` |
| 막음 | `git reset --hard`, `git checkout -- …`·`.`, `git restore .`, `git branch -D`, `git stash drop`·`clear`, `git clean`, `dd`, `mkfs*`, `shred` |
| 물어봄 | `git stash pop`·`apply` |
| 허용 | `git stash`, `git stash push`·`save` (명령 전체가 이것일 때만) |

- 훅의 허용은 사용자 설정의 막음·물어봄 규칙을 넘지 못한다.
- `.env.example`처럼 이름이 정확히 `.env`가 아닌 파일은 막지 않는다.

## 담지 않은 것
| 설정 | 이유 | 필요하면 |
|---|---|---|
| WebFetch 허용 도메인 | 프로젝트마다 다른 값 | 프로젝트 `.claude/settings.json`에 넣는다 |
| `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` | 플러그인은 env를 담지 못함 | `settings.json`의 `env`에 `"1"`로 넣는다 |
| sandbox, outputStyle | 개인·프로젝트 설정 | 각 설정 파일에 둔다 |

## 전제
- 훅 스크립트는 `python3`로 돈다.
- 검사 명령은 프로젝트 루트의 `check.sh`(실행 권한)다. 스택별 차이는 이 파일에만 둔다.
- 로그와 상태는 프로젝트의 `.claude/`에 쓴다: `danger-log.txt`, `hook-log.txt`, `stop-retry.json`, `stop-pass.txt`(마지막 통과 지문). `.gitignore`에 넣어 두면 좋다.
- 이미 같은 훅을 프로젝트 `settings.json`에 걸어 둔 곳에서 켜면 훅이 두 번 돈다.

## 쓰는 법
| 할 일 | 명령 |
|---|---|
| 이 세션에만 켜기 | `claude --plugin-dir ./plugins/core` |
| 형식·훅 검사 | `./plugins/core/check.sh` |
| 고친 뒤 다시 읽기 | 세션 안에서 `/reload-plugins` |
