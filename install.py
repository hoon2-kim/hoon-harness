"""hoon-harness를 프로젝트 안으로 복사해 넣는다. 다시 돌리면 훅 스크립트를 최신으로 덮어쓴다(업데이트 겸용).

쓰는 법: python3 install.py <프로젝트 경로>
- 훅 스크립트 → <프로젝트>/.claude/hooks/ (하네스 소유: 항상 덮어쓰고, 원본에서 빠진 훅은 지움)
- 에이전트 → <프로젝트>/.claude/agents/ (없을 때만. 프로젝트에서 고친 것은 건드리지 않음)
- 스킬(/spec, /next) → <프로젝트>/.claude/skills/<이름>/ (하네스 소유: 같은 이름 폴더는 덮어씀. 사용자 스킬은 그대로)
- 훅 연결·deny 규칙 → <프로젝트>/.claude/settings.json (사용자 설정은 그대로, 없는 것만 추가, 빠진 하네스 훅 연결은 지움)
- 로그 파일 → <프로젝트>/.gitignore (없는 줄만 추가)
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parent / "plugins" / "core"
IGNORE_LINES = [".env", ".claude/stop-retry.json", ".claude/stop-pass.txt", ".claude/hooks/__pycache__/"]
HOOK_PREFIX = "$CLAUDE_PROJECT_DIR/.claude/hooks/"


def fail(msg):
    print(f"FAIL: {msg}")
    sys.exit(1)


if len(sys.argv) != 2:
    fail("쓰는 법: python3 install.py <프로젝트 경로>")
project = Path(sys.argv[1]).expanduser().resolve()
if not project.is_dir():
    fail(f"폴더가 없음: {project}")

claude = project / ".claude"
settings_file = claude / "settings.json"
# 무엇이든 복사하기 전에 settings.json부터 읽는다. 깨져 있으면 아무것도 바꾸지 않고 멈춘다
settings = {}
if settings_file.is_file():
    try:
        settings = json.loads(settings_file.read_text(encoding="utf-8"))
    except ValueError as e:
        fail(f"{settings_file}가 올바른 JSON이 아님 ({e}). 고친 뒤 다시 실행하세요")

# 1. 훅 스크립트: 하네스가 관리하므로 항상 덮어씀
hooks_dir = claude / "hooks"
hooks_dir.mkdir(parents=True, exist_ok=True)
names = {f.name for f in (CORE / "scripts").glob("*.py")}
for name in sorted(names):
    shutil.copy(CORE / "scripts" / name, hooks_dir / name)
for f in hooks_dir.glob("*.py"):
    if f.name not in names:  # 예전 버전 하네스가 넣었고 지금 원본에는 없는 훅
        f.unlink()
        print(f"옛 훅 삭제: .claude/hooks/{f.name}")
version = json.loads((CORE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
(hooks_dir / "VERSION").write_text(version + "\n", encoding="utf-8")
print(f"훅 스크립트 → .claude/hooks/ (v{version})")

# 2. 에이전트: 없을 때만 복사
agents_dir = claude / "agents"
agents_dir.mkdir(exist_ok=True)
for f in sorted((CORE / "agents").glob("*.md")):
    dest = agents_dir / f.name
    if not dest.exists():
        shutil.copy(f, dest)
        print(f"에이전트 추가: .claude/agents/{f.name}")
    elif dest.read_bytes() != f.read_bytes():
        print(f"에이전트 건너뜀(프로젝트 버전 유지): .claude/agents/{f.name}")

# 2-1. 스킬: 하네스 것만 덮어씀
# shortcut: 하네스에서 빠진 스킬 폴더는 지우지 않음, 스킬 이름을 바꾸는 일이 생기면 그때 지우기 추가
skills_dir = claude / "skills"
for src in sorted(d for d in (CORE / "skills").iterdir() if (d / "SKILL.md").is_file()):
    shutil.copytree(src, skills_dir / src.name, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    print(f"스킬 → .claude/skills/{src.name}/")

# 3. 훅 연결: 플러그인 hooks.json을 원본으로, 경로만 프로젝트 기준으로 바꿔 없는 것만 추가
wanted = json.loads((CORE / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
mine = settings.setdefault("hooks", {})


def stale(cmd):
    """.claude/hooks/를 가리키지만 지금 원본에 없는 하네스 훅 연결인가. 사용자가 건 다른 훅은 False."""
    if HOOK_PREFIX not in cmd:
        return False
    return cmd.split(HOOK_PREFIX, 1)[1].split('"', 1)[0] not in names


removed = 0
for event in list(mine):
    for grp in mine[event]:
        keep = [x for x in grp.get("hooks", []) if not stale(x.get("command", ""))]
        removed += len(grp.get("hooks", [])) - len(keep)
        grp["hooks"] = keep
    mine[event] = [grp for grp in mine[event] if grp.get("hooks")]
    if not mine[event]:
        del mine[event]
added = 0
for event, groups in wanted.items():
    for g in groups:
        matcher = g.get("matcher")
        for h in g["hooks"]:
            cmd = h["command"].replace("${CLAUDE_PLUGIN_ROOT}/scripts", "$CLAUDE_PROJECT_DIR/.claude/hooks")
            existing = mine.setdefault(event, [])
            # 같은 스크립트를 matcher마다 따로 걸 수 있으므로 중복은 같은 matcher 안에서만 본다
            same = [grp for grp in existing if grp.get("matcher") == matcher]
            if any(x.get("command") == cmd for grp in same for x in grp.get("hooks", [])):
                continue
            group = same[0] if same else None
            if group is None:
                group = {"matcher": matcher, "hooks": []} if matcher else {"hooks": []}
                existing.append(group)
            group.setdefault("hooks", []).append({**h, "command": cmd})
            added += 1

# 4. 권한: deny는 되돌릴 수 없는 명령, ask는 패키지 설치. 없는 규칙만 뒤에 덧붙이고 기존 규칙은 그대로
perms = json.loads((CORE / "permissions.json").read_text(encoding="utf-8"))
new_count = {}
for kind in ("deny", "ask"):
    mine_rules = settings.setdefault("permissions", {}).setdefault(kind, [])
    new_rules = [r for r in perms.get(kind, []) if r not in mine_rules]
    mine_rules.extend(new_rules)
    new_count[kind] = len(new_rules)

settings_file.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"settings.json: 훅 연결 새로 {added}개, 옛 연결 삭제 {removed}개, deny 규칙 새로 {new_count['deny']}개, ask 규칙 새로 {new_count['ask']}개")

# 5. .gitignore: 없는 줄만 추가
gi = project / ".gitignore"
text = gi.read_text(encoding="utf-8") if gi.is_file() else ""
missing = [l for l in IGNORE_LINES if l not in text.splitlines()]
if missing:
    gi.write_text(text + ("" if text.endswith("\n") or not text else "\n") + "\n".join(missing) + "\n", encoding="utf-8")
    print(f".gitignore에 {len(missing)}줄 추가")

# 브랜치·자동 커밋·PR·Stop 건너뛰기가 모두 git을 전제로 한다. 막지는 않고 알린다
try:
    in_git = subprocess.run(["git", "-C", str(project), "rev-parse", "--is-inside-work-tree"], capture_output=True).returncode == 0
except FileNotFoundError:
    in_git = False
if not in_git:
    print("알림: git 저장소가 아니라 /spec의 기능 브랜치, /next의 자동 커밋·PR이 동작하지 않습니다. `git init -b main` 후 설치 커밋을 하세요.")

for name, loop in [("check.sh", "응답마다 도는 바깥 루프(Stop)"), ("check-file.sh", "파일마다 도는 안쪽 루프(lint)")]:
    if not (project / name).is_file():
        print(f"알림: {name}가 없어 {loop}가 꺼진 상태입니다. 프로젝트 루트에 실행 권한과 함께 만드세요(예시: hoon-harness README).")
print("완료. Claude Code를 다시 시작하면 훅이 켜집니다.")
