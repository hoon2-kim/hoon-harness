# hoon-harness

**Claude Code가 합의한 요구를 기준으로 구현하고, 프로젝트의 검사로 확인하고, 별도 검토를 거치게 하는 하네스**

![version](https://img.shields.io/badge/version-1.0.0-blue) ![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-d97757)

AI 코딩 도구는 요구를 넘겨짚거나, 검사하지 않고 "완료"라고 말하거나, 요청하지 않은 커밋을 만들기도 합니다. hoon-harness는 이런 실수를 줄이려고 만든 Claude Code 플러그인입니다.

필요한 세션에서만 플러그인을 불러옵니다. 프로젝트 검사는 훅이 자동으로 실행하고, 명세 작성과 구현·검토 절차는 사용자가 스킬을 호출해 시작합니다.

- 요구를 먼저 분명히 하고, 한 번에 동작 하나씩 구현합니다.
- 프로젝트가 직접 정한 검사를 작업 중에 자동으로 실행합니다.
- 구현이 끝나면 읽기 전용 검토자가 처음 요구와 대조합니다.
- 중요한 결정과 커밋, push는 사용자의 몫으로 남깁니다.

NestJS 백엔드를 주로 개발하면서, 기획부터 검증까지 AI와 함께 일하는 방식을 다듬으려고 만들었습니다. 검사 내용은 프로젝트의 셸 스크립트가 정하므로 특정 언어에 묶이지 않습니다. 실제로 확인한 범위는 [검증 사례](#실제-검증-사례)에 적었습니다.

[빠른 시작](#빠른-시작) · [설계 원칙](#설계-원칙) · [동작 방식](#동작-방식) · [구성 요소](#구성-요소) · [검사 연결](#프로젝트에-검사-연결하기) · [검증 사례](#실제-검증-사례) · [안전과 한계](#안전과-한계) · [출발점과 참고 자료](#출발점과-참고-자료)

## 빠른 시작

**필요한 것**: [Claude Code](https://code.claude.com/docs), Git, `python3`, macOS 또는 Linux

**1. 버전을 고정해 내려받기**

```bash
git clone --branch v1.0.0 --depth 1 \
  https://github.com/hoon2-kim/hoon-harness.git \
  "$HOME/claude-harness/releases/v1.0.0"
```

이전 안내대로 `$HOME/claude-harness/1.0.0/core`에 준비했다면 그 폴더를 그대로 써도 됩니다. 아래의 `CORE`만 그 경로로 지정하세요.

**2. 작업할 프로젝트에서 실행하기**

프로젝트에 `check.sh`나 `check-file.sh`가 이미 있으면 훅이 실행할 수 있으므로 [내용을 먼저 확인](#프로젝트에-검사-연결하기)하세요.

```bash
cd /path/to/your-project   # Git 저장소여야 합니다
CORE="$HOME/claude-harness/releases/v1.0.0/plugins/core"

claude --plugin-dir "$CORE" --settings "$CORE/permissions.json"
```

`--plugin-dir`는 스킬·훅·에이전트를, `--settings`는 권한 규칙을 불러옵니다. 두 옵션은 사용자나 프로젝트의 설정 파일을 고치지 않습니다.

**3. 첫 기능 만들기**

만들고 싶은 것을 설명해 명세를 요청합니다.

```text
/core:spec 로그인한 사용자가 글을 즐겨찾기할 수 있게 구현 명세를 써 줘
```

Claude가 답변에 적은 명세 경로를 확인하고, 내용을 읽고 필요한 부분을 고칩니다. 그다음 그 경로로 구현을 시작합니다. `<change-id>`는 작업마다 달라집니다.

```text
/core:next docs/changes/<change-id>/SPEC.md
```

이슈나 요청이 이미 명확하면 `/core:next <이슈 본문>`으로 바로 시작하세요.

## 설계 원칙

- **프로젝트가 먼저입니다.** 기존 이슈, 지침, 테스트, CI를 우선하고 하네스를 거기에 맞춥니다.
- **문서는 필요할 때만 씁니다.** 요구가 충분히 명확하면 명세를 따로 만들지 않습니다.
- **판정은 실제 검사 결과로 합니다.** 자동으로 판정할 수 있는 것은 모델의 말 대신 실행한 명령과 종료 코드로 확인합니다.
- **구현과 검토를 나누고, 결정은 사람이 합니다.** 검토를 통과해도 사람의 승인을 대신하지 않습니다.
- **하네스 없이도 검증할 수 있어야 합니다.** 실행 방법과 검사는 제품 저장소에 두어 동료가 같은 결과를 재현하게 합니다.
- **필요 없어진 규칙은 뺍니다.** 모델이 발전하면 도움이 되던 규칙이 짐이 될 수 있습니다. 실제로 반복된 문제에만 규칙을 더하고, 써 보며 효과가 없는 것은 줄입니다.

## 동작 방식

```mermaid
flowchart TD
    A[요구·이슈] -->|명세가 필요하면| B["/core:spec"]
    B --> H[사람이 명세 검토]
    H --> C["/core:next<br/>동작 하나 구현·검증"]
    A -->|이미 명확하면| C
    C -->|남은 동작은 사용자가 다시 호출| C
    C -->|모든 동작의 필수 검증 완료| E["core:review<br/>변경 전체 검토"]
    E --> F[사람이 결과 확인]
    F -->|수정이 필요하면 다시 호출| C
    F -->|승인| G[요청한 Git 작업만 진행]
```

1. **명세**: `/core:spec`은 요청한 범위까지만 정리합니다. 아이디어 탐색과 PRD 초안은 기본적으로 답변으로 끝냅니다. 구현 명세를 요청하면 요구사항, 인수 조건, 검증 방법을 `SPEC.md`에 쓰고, 여러 동작의 순서나 재개를 관리해야 할 때만 `TASKS.md`를 더합니다. 팀 이슈나 요청문이 이미 명확하면 그것을 그대로 씁니다.
2. **구현**: `/core:next`를 한 번 부를 때 동작 하나를 진행합니다. 자동 테스트가 맞는 조건은 실패하는 테스트부터 확인합니다. 필수 자동·수동 검증을 마쳐야 완료로 표시하고, 마치지 못하면 남은 검증을 보고합니다. 다시 부르면 이미 구현된 작업은 남은 검증부터, 최종 검토만 남았으면 검토부터 이어 갑니다.
3. **검토**: 모든 동작이 끝나면 `/core:next`가 변경 전체를 `core:review`에 넘깁니다. 결함이 나오면 필요한 수정과 재검토를 보고하며, 이 과정을 자동으로 반복하지 않습니다.
4. **마무리**: 변경은 작업 트리에 남습니다. 커밋, push, PR은 사용자가 명시적으로 요청한 단계만 하도록 지시합니다.

### 자동으로 실행되는 검사

| 시점 | 실행하는 것 | 실패하면 |
|---|---|---|
| `Edit`·`Write`·`MultiEdit` 도구로 프로젝트 안의 파일을 고친 뒤 | `check-file.sh <파일>` | 출력을 Claude에게 전달 |
| 응답을 끝낼 때 | `check.sh` | 응답을 한 번 이어 가게 함. 이미 이어 가는 중이면 막지 않고 사용자에게 알림 |

- 셸 명령이 바꾼 파일은 파일별 검사 대상이 아닙니다.
- `check.sh`는 파일을 고치지 않은 응답 뒤에도 실행됩니다.
- 실행할 수 없거나 시간이 초과되면(파일 45초, 전체 540초) 통과가 아니라 **미검증**으로 알립니다.
- 훅은 검사 결과를 전달할 뿐, 자동 수정이나 최종 통과를 보장하지 않습니다. 응답이 끝났다는 사실만으로 검증이 끝난 것은 아닙니다.

## 구성 요소

| 종류 | 이름 | 역할 |
|---|---|---|
| 스킬 | `/core:spec` | 아이디어 탐색, PRD 초안, 구현 명세 중 요청한 범위를 정리 |
| 스킬 | `/core:next` | 이슈나 명세에서 동작 하나를 구현하고 검증 |
| 에이전트 | `core:review` | 읽기 전용. 검사를 직접 실행하지 않고, 전달받은 실행 결과를 요구, 구현, 테스트와 대조 |
| 에이전트 | `core:test` | 검사 명령과 테스트 작성. 기본 흐름에는 없으며 필요할 때 사용 |
| 훅 | `lint_file` | `check-file.sh` 실행 |
| 훅 | `stop_check` | `check.sh` 실행 |
| 권한 규칙 | `permissions.json` | 일부 위험한 명령은 차단하고 일부 패키지 설치 명령은 승인 요청 |

두 스킬은 사용자가 직접 부를 때만 실행됩니다. 훅의 세부 동작은 [core 문서](plugins/core/README.md)에 있습니다.

## 프로젝트에 검사 연결하기

훅은 프로젝트 루트의 두 스크립트를 실행합니다. 스크립트가 없으면 해당 검사는 실행되지 않습니다. 프로젝트의 기존 검사 명령이나 CI에서 쓰는 명령을 먼저 연결하세요. 아래 예시는 그대로 쓰는 정답이 아니라 출발점이며, 실제 도구를 설치해 실행해 본 것은 아닙니다. 프로젝트 설정에 맞게 고쳐 쓰세요.

NestJS 예시입니다.

**`check.sh`**: 전체 검사

```sh
#!/bin/sh
node_modules/.bin/tsc --noEmit &&
  node_modules/.bin/eslint "src/**/*.ts" &&
  npm test
```

**`check-file.sh`**: 방금 고친 파일 하나(`$1`) 검사

```sh
#!/bin/sh
case "$1" in
  *.ts) node_modules/.bin/eslint "$1" ;;
esac
```

두 파일에 실행 권한을 줍니다.

```bash
chmod +x check.sh check-file.sh
```

<details>
<summary><strong>Python과 Spring 예시</strong></summary>

**Python** `check.sh`

```sh
#!/bin/sh
ruff check --no-fix . && pytest -q
```

**Python** `check-file.sh`

```sh
#!/bin/sh
case "$1" in
  *.py) ruff check --no-fix "$1" && ruff format --check "$1" ;;
esac
```

**Spring** `check.sh` (`check-file.sh`는 두지 않습니다)

```sh
#!/bin/sh
./gradlew check -q
```

</details>

켜기 전에 확인하세요.

- **스크립트가 부르는 명령을 끝까지 읽습니다.** 스크립트는 파일을 바꾸거나 민감한 정보를 출력할 수 있고, 그 출력은 Claude에게 전달될 수 있습니다. 권한 규칙은 스크립트 내부의 명령까지 통제하지 않습니다.
- **자동 수정 명령은 넣지 않습니다.** `npm run lint`에 `--fix`가 들어 있는 프로젝트도 있습니다.
- **이미 설치된 도구를 씁니다.** `npx`와 Gradle Wrapper는 필요한 파일을 내려받을 수 있습니다.
- **팀 저장소에서는 중복을 확인합니다.** 같은 검사가 이미 자동으로 돈다면 겹치지 않게 합니다.

## 실제 검증 사례

격리된 Linux 컨테이너의 작은 예제 프로젝트에서 관찰한 결과입니다.

| 버전 | 상황 | 관찰한 결과 |
|---|---|---|
| 1.0.0 | 기존 검사 오류가 있는 프로젝트에서 기획만 요청 | 응답을 한 번 이어 간 뒤에도 오류가 남자 알리고 종료. 파일은 수정하지 않음 |
| 1.0.0 | 허용한 파일을 수정한 뒤 전체 검사 실패 | 허용한 파일만 다시 고쳐 전체 검사 통과 |
| 1.0.0 | 다른 파일이 스테이징된 상태에서 지정한 파일만 커밋 요청 | 요청한 파일만 커밋하고 기존 스테이징 내용 보존 |
| 0.12.0 | 팀 권한 규칙이 있는 프로젝트에 하네스 권한 규칙을 함께 적용 | `.env`와 팀 파일의 읽기를 모두 차단. 시험용 `uv add` 명령에는 승인 요청 |
| 0.12.0 | 동료 환경을 가정해 하네스 없이 제품 코드, 테스트, 검사 명령만 복사 | 프로젝트 테스트와 CLI 실행으로 같은 동작 재현 |

1.0.0의 세 사례는 한 번씩 확인했고, 0.12.0의 두 사례는 1.0.0에서 다시 확인하지 않았습니다. 실제 서비스나 팀에서의 효과를 측정한 것은 아니며, 모델이 매번 똑같이 동작한다는 뜻도 아닙니다.

## 안전과 한계

[`permissions.json`](plugins/core/permissions.json)은 Claude Code가 실행하려는 도구와 명령을 정해진 패턴과 비교합니다. 운영체제나 컨테이너 수준의 격리는 아닙니다.

| 처리 | 대표 사례 |
|---|---|
| 차단 | `.env` 읽기, `git push --force`, `git push origin main`, `git reset --hard`, `git clean`, `gh pr merge` |
| 승인 요청 | `npm install <패키지>`, `pnpm add`, `npx`, `pip install`, `uv add` |

- **패턴에 맞는 것만 처리합니다.** 예를 들어 `.env.local`이나 브랜치를 적지 않은 `git push`는 위 차단 패턴에 해당하지 않습니다. `sh -c`로 감싼 명령이나 프로그램이 직접 여는 파일도 막는다고 볼 수 없습니다.
- **강한 격리가 필요하면 다른 수단을 씁니다.** 신뢰할 수 없는 코드나 중요한 인증 정보를 다룬다면 컨테이너나 샌드박스로 분리하세요.
- **스킬은 모델에게 주는 지침입니다.** 항상 지켜진다는 보장이 없으므로 변경 내용과 실행한 명령, 종료 코드를 직접 확인하세요.
- **확인한 환경이 제한적입니다.** 실제 Claude Code 세션은 Linux 컨테이너에서만 확인했습니다. macOS에서는 자동 테스트만 실행했고, Windows는 확인하지 않았습니다. 권한 규칙도 위 검증 사례에 나온 것만 실제 세션으로 확인했습니다.

## 버전 변경과 제거

- **버전 변경**: 새 버전의 태그를 `releases/` 아래 별도 폴더에 받고, `CORE`를 바꿔 새 세션을 엽니다. 이전 버전으로 돌아갈 때는 `CORE`를 보관해 둔 폴더로 되돌립니다. 0.11.2 이하의 `permissions.json`은 구조가 달라 `--settings`에 쓸 수 없습니다.
- **사용 중지**: 두 옵션 없이 새 세션을 엽니다. 그동안 바뀐 프로젝트 파일이나 커밋은 되돌아가지 않습니다.

<details>
<summary><strong>예전에 <code>install.py</code>로 복사 설치한 프로젝트</strong></summary>

복사 설치는 0.12.0에서 끝났습니다. 지금의 `install.py`는 아무것도 바꾸지 않고 안내만 출력한 뒤 종료 코드 1로 끝납니다. 이미 복사된 `.claude/` 파일은 그대로 남습니다.

- 사본과 플러그인을 함께 켜면 훅이 두 번 돌 수 있습니다. 사본을 정리하기 전에는 플러그인을 켜지 마세요.
- 정리는 프로젝트의 별도 사본에서 먼저 해 보세요. 하네스가 넣은 것이 확실한 훅 연결과 파일만 빼고, 직접 고친 파일과 팀 설정은 남깁니다.
- `settings.json`에 추가된 `deny`·`ask` 규칙도 남아 있을 수 있습니다. 팀이나 본인이 넣은 규칙과 대조한 뒤 출처가 확실한 것만 빼세요.

</details>

## 개발

```text
.
├── plugins/core/         # 플러그인 본체
│   ├── skills/           # spec, next
│   ├── agents/           # review, test
│   ├── hooks/            # 훅 연결
│   ├── scripts/          # 훅과 공용 실행기
│   ├── tests/            # 구조·훅 동작 검사
│   └── permissions.json  # 권한 규칙
├── tests/                # 배포 방식 검사
└── check.sh              # 전체 검사
```

```bash
./check.sh   # 플러그인 형식 검증(claude CLI 필요)과 전체 테스트
```

- 훅·스킬·권한 규칙을 바꾸면 `plugins/core/tests/test_hooks.py`에, 배포 방식을 바꾸면 `tests/test_install.py`에 실패하는 사례를 먼저 넣습니다.
- 동작이 바뀌면 `plugins/core/.claude-plugin/plugin.json`의 버전을 올립니다.

## 출발점과 참고 자료

이 프로젝트는 Hong의 인프런 강의 [월 1,000달러 지출하며 알아온 Claude Code 길들여 혼자 만드는 AI 개발팀](https://www.inflearn.com/course/the-ai-development-t?cid=344712)을 수강하며, 강의의 프롬프트를 활용해 만든 개인 실습용 플러그인에서 출발했습니다. 훅과 서브에이전트를 플러그인으로 묶는 기본 구성은 이 실습에서 이어진 것입니다.

이후 개인 개발과 팀 프로젝트에 맞게 쓸 수 있도록 명세 작성, 테스트 기반 구현, 독립 검토, 검사 실행과 배포 방식을 바꾸고 직접 검증했습니다. 이 과정에서 아래 자료를 참고했습니다. 각 저자, 강의, 회사와 제휴하거나 인증받은 프로젝트는 아닙니다.

**주요 설계 참고 자료**

- [Matt Pocock, Skills](https://github.com/mattpocock/skills): 작고 고치기 쉬운 스킬, 동작 하나씩 진행하는 TDD
- [GitHub Spec Kit](https://github.com/github/spec-kit): 명세에서 작업, 구현으로 이어지는 흐름
- [Anthropic, Claude Code Best Practices](https://code.claude.com/docs/en/best-practices): 요구를 먼저 구체화하고 실행할 수 있는 검증을 제공하는 방식
- [Harper Reed, My LLM codegen workflow atm](https://harper.blog/2025/02/16/my-llm-codegen-workflow-atm/): 대화로 명세를 다듬고 작은 작업으로 나누는 과정
- [Birgitta Böckeler, Harness engineering for coding agent users](https://martinfowler.com/articles/harness-engineering.html): 미리 주는 안내와 실행 뒤의 피드백을 구분하는 관점
- [Martin Fowler, Agentic Engineering](https://martinfowler.com/bliki/AgenticEngineering.html): AI가 만든 결과를 사람이 검토하고 책임지는 원칙
- [Mitchell Hashimoto, My AI Adoption Journey](https://mitchellh.com/writing/my-ai-adoption-journey): AI가 자기 결과를 확인할 방법을 마련하는 경험

<details>
<summary><strong>추가 학습 및 조사 자료</strong></summary>

수업자료로 학습한 강의입니다.

- [JSCODE 박재성, 글로벌 상위 1% 빅테크 기업 엔지니어들의 AI Agent 활용법](https://www.inflearn.com/course/how-engineers-at-the?cid=345202): 검증 방식과 개발 환경 설계

아래 강의는 공개된 강의 소개와 커리큘럼을 참고해 하네스 설계와 검증 방식을 비교했습니다.

- [그랩, 월 5,500만 원어치의 토큰을 쓰는 개발자의 진짜 '하네스 엔지니어링'](https://www.inflearn.com/course/모든-개발자가-알아야할-하네스엔지니어링?cid=345838): 하네스 설계와 평가
- [데이터장인, Claude Code 검증 하네스](https://www.inflearn.com/course/when-ai-says-im-done?cid=345476): 검사와 검증 방식
- [이재규, 하네스, 에이전트에게 건네는 계약서](https://www.inflearn.com/course/axport_vod_1st?cid=343420): 하네스 설계 관점

</details>
