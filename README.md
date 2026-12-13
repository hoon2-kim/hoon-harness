# hoon-harness

개인 프로젝트·과제에 복사해 넣는 Claude Code 하네스. 원본은 이 레포 한 곳, 각 프로젝트에는 사본이 들어간다.

## 설계: 스펙 → 두 겹 루프 → 검토
스펙 주도 개발(Anthropic 공식 "인터뷰 → SPEC.md → 새 세션에서 구현", Harper Reed의 spec → todo, spec-kit의 Specify→Tasks→Implement)과 루프 엔지니어링(기계가 판정하는 멈춤 조건, 작성자와 검토자 분리)을 따른다. 훅은 루프에 필요한 두 개만 둔다.

| 층 | 언제 | 무엇이 | 실패하면 |
|---|---|---|---|
| 앞단: 스펙 | 기능·과제 시작 | `/spec` 스킬 → 인터뷰(요구사항 → 설계 논의: 3계층·데이터 구조) → `docs/SPEC.md`(요구사항 ID·인수 조건), `docs/TASKS.md`(체크리스트 = 세션을 넘는 진행 상태). 기본 브랜치 위면 기능 브랜치(`feat/todo-crud`)부터 만듦 | 정해지지 않은 것은 코드 전에 질문으로 드러남 |
| 한 바퀴 | 작업마다 | `/next` 스킬 → 첫 미완료 작업 하나: 실패하는 테스트 → 구현 → `check.sh` → 체크 → **자동 커밋**(`feat(api): 할 일 생성 API 추가`처럼 Conventional Commits + 한글, 작업 번호 없음) | 레포에 PR 템플릿·커밋 규칙이 있으면 그것을 따름. 끝 조건을 못 맞추면 멈추고 보고. 비밀 파일이 보이면 커밋하지 않음 |
| 안쪽 루프 | 파일을 고칠 때마다 | `lint_file` 훅 → 프로젝트의 `check-file.sh <파일>` | Claude가 출력을 보고 바로 고침 |
| 바깥 루프 | 응답을 끝낼 때마다 | `stop_check` 훅 → 프로젝트의 `check.sh` | 종료를 막고 최대 3번 다시 시도. 통과 뒤 바뀐 게 없으면 건너뜀 |
| 막기 | 명령 실행 전 | `settings.json` `permissions.deny`·`ask` | deny: `.env` 읽기, 강제 push, `reset --hard`, Claude의 PR 머지와 main 직접 push 같은 되돌릴 수 없는 것만. ask: 패키지 설치(`pnpm add`, `npm install <패키지>`, `npx`, `pip install` 등)는 늘 승인을 물음. 나머지는 Claude Code 기본 동작에 맡김 |
| 검토자 | 작업을 다 끝냈을 때 | 에이전트 `review`(읽기 전용, SPEC.md와 대조), `test`(검사 작성) | 지적은 TASKS.md에 새 작업으로 |
| PR | 모든 작업 + 검토 통과 | `/next` → 브랜치 push → `gh pr create --base <기본 브랜치>`(제목은 커밋 형식, 본문: 개요·주요 변경 사항·커밋별로 보기·테스트·리뷰 포인트·확인하지 못한 것). SPEC 하나 = PR 하나, 작업 3~5개·변경 400줄 안팎 | 머지는 사람이 함. CLAUDE.md에 "자동 커밋 끔"·"자동 PR 끔"을 쓰면 꺼짐(회사 레포용) |

- PR 크기는 `/spec`에서 정하고(작업 3~5개, 생성 코드 빼고 400줄 안팎), `/next`가 PR을 열기 전에 변경량을 재서 넘으면 알린다. 작업 하나 = 커밋 하나이고 커밋마다 `check.sh`를 통과하므로 PR은 커밋별로 따라 읽을 수 있다.
- 머지 방식: 작은 PR은 squash, 커밋이 의미 단위로 정리돼 있으면 rebase merge. 팀 규칙이 우선이고, 머지는 사람이 한다.
- effort(생각하는 깊이): `/spec`과 review는 high, `/next`는 medium. 스킬·에이전트 frontmatter에 적어 두어 세션 설정과 상관없이 단계마다 같다. 기능당 한 번인 판단에는 쓰고, 반복되면서 `check.sh`가 받치는 작업에는 아낀다. 막힌 작업만 프롬프트에 `ultrathink`를 넣어 그 턴만 올린다.
- deny 규칙은 `ls && git reset --hard`처럼 이어진 명령에도 적용된다. 다만 공식 문서도 밝히듯 보안 경계는 아니다(`sh -c` 같은 우회는 못 막음).
- 스킬은 언어와 상관없는 절차(spec, next)만 둔다. 내 컨벤션 스킬은 같은 요청을 세 번째 쓰려는 순간에 만든다.

## 새 프로젝트 시작 순서
1. 폴더를 만들고 `git init`, 프레임워크 뼈대 생성(예: `npx @nestjs/cli new .`)
2. `python3 ~/Desktop/hoon-harness/install.py .` → `claude`
3. `/spec <요구 원문>` → 인터뷰에 답함 → SPEC.md·TASKS.md를 직접 검토하고 커밋
4. `/clear` 뒤 `/next`를 반복한다. 첫 작업은 보통 `check.sh`·`check-file.sh` 만들기
5. 작업이 다 끝나면 `/next`가 review로 SPEC과 대조. 제출 전 검증은 TASKS의 마지막 작업으로 둔다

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
| `.claude/skills/` | `spec`, `next`. 하네스 소유라 같은 이름 폴더는 덮어씀. 내가 만든 다른 스킬은 그대로 |
| `.claude/settings.json` | 사용자 설정은 그대로. 없는 훅 연결·deny 규칙만 추가하고, 원본에서 빠진 하네스 훅 연결은 지움. JSON이 깨져 있으면 아무것도 안 바꾸고 멈춤 |
| `.gitignore` | 훅 로그 줄 추가 |

- 넣은 뒤 Claude Code를 다시 시작한다. 프로젝트 레포에 `.claude/`를 커밋하면 과제 채점자도 같은 훅으로 재현할 수 있다.
- 팀 레포에 커밋하기 전에는 팀과 먼저 합의한다.
- 플러그인으로 모든 폴더에 켤 수도 있다(`claude plugin marketplace add hoon2-kim/hoon-harness` → `claude plugin install core@hoon-harness`). 단 플러그인은 permissions를 담지 못해 deny 규칙이 빠지고, 복사본과 함께 켜면 훅이 두 번 돈다.

## 프로젝트에 붙이는 법
두 파일 모두 프로젝트 루트에 실행 권한과 함께 둔다. 없으면 그 루프만 꺼진다. 언어 차이는 이 두 파일에만 둔다.

| 스택 | `check.sh` (응답마다) | `check-file.sh` (파일마다, `$1` = 고친 파일) |
|---|---|---|
| NestJS | `npx tsc --noEmit && npm run lint && npm test` | `case "$1" in *.ts) npx eslint --fix "$1" ;; esac` |
| Spring | `./gradlew check -q` | 파일 단위 lint가 번거로우니 두지 않고 check.sh에 맡김 |
| Python | `ruff check . && pytest -q` | `case "$1" in *.py) ruff check --fix "$1" && ruff format "$1" ;; esac` |

## 키우는 규칙
- 같은 실수가 두 번 나오면 둘 곳을 고른다: 늘 지킬 규칙 → CLAUDE.md, 절차 → 스킬, 기계로 확인할 것 → check.sh·check-file.sh, 되돌릴 수 없는 명령 → deny.
- 훅을 바꾸면 `plugins/core/tests/test_hooks.py`에, 설치 방식을 바꾸면 `tests/test_install.py`에 사례를 먼저 넣고 실패를 확인한다.
- 바꾸면 `plugin.json`의 version을 올린다.

## 다음 후보 (필요해지면)
| 후보 | 언제 |
|---|---|
| 내 컨벤션 스킬(예: 과제 제출 검증) | 같은 요청을 세 번째 쓸 때 |
| 프롬프트 기록 훅 | 과제마다 used_prompts.md를 손으로 정리하는 게 반복될 때 |
| 샌드박스(`sandbox.enabled`) | 셸 명령의 쓰기를 프로젝트 안으로 묶고 싶을 때 |
