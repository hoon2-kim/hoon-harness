"""hoon-harness를 프로젝트 안으로 복사해 넣는다. 다시 돌리면 훅 스크립트를 최신으로 덮어쓴다(업데이트 겸용).

쓰는 법: python3 install.py <프로젝트 경로>
- 훅 스크립트 → <프로젝트>/.claude/hooks/ (항상 덮어씀)
- 에이전트 → <프로젝트>/.claude/agents/ (없을 때만. 프로젝트에서 고친 것은 건드리지 않음)
- 훅 연결 → <프로젝트>/.claude/settings.json (기존 키와 훅은 그대로, 없는 연결만 추가)
- 로그 파일 → <프로젝트>/.gitignore (없는 줄만 추가)
"""
import json
import shutil
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parent / "plugins" / "core"
IGNORE_LINES = [".claude/hook-log.txt", ".claude/danger-log.txt", ".claude/stop-retry.json",
                ".claude/stop-pass.txt", ".claude/hooks/__pycache__/"]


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
for f in sorted((CORE / "scripts").glob("*.py")):
    shutil.copy(f, hooks_dir / f.name)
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

# 3. 훅 연결: 플러그인 hooks.json을 원본으로, 경로만 프로젝트 기준으로 바꿔 없는 것만 추가
wanted = json.loads((CORE / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
mine = settings.setdefault("hooks", {})
added = 0
for event, groups in wanted.items():
    for g in groups:
        matcher = g.get("matcher")
        for h in g["hooks"]:
            cmd = h["command"].replace("${CLAUDE_PLUGIN_ROOT}/scripts", "$CLAUDE_PROJECT_DIR/.claude/hooks")
            existing = mine.setdefault(event, [])
            # 같은 스크립트가 matcher마다 따로 걸리므로(guard_permissions: Bash, Read) 중복은 같은 matcher 안에서만 본다
            same = [grp for grp in existing if grp.get("matcher") == matcher]
            if any(x.get("command") == cmd for grp in same for x in grp.get("hooks", [])):
                continue
            group = same[0] if same else None
            if group is None:
                group = {"matcher": matcher, "hooks": []} if matcher else {"hooks": []}
                existing.append(group)
            group.setdefault("hooks", []).append({**h, "command": cmd})
            added += 1
settings_file.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"훅 연결 → .claude/settings.json (새로 {added}개)")

# 4. .gitignore: 없는 줄만 추가
gi = project / ".gitignore"
text = gi.read_text(encoding="utf-8") if gi.is_file() else ""
missing = [l for l in IGNORE_LINES if l not in text.splitlines()]
if missing:
    gi.write_text(text + ("" if text.endswith("\n") or not text else "\n") + "\n".join(missing) + "\n", encoding="utf-8")
    print(f".gitignore에 {len(missing)}줄 추가")

if not (project / "check.sh").is_file():
    print("알림: check.sh가 없어 Stop 검사가 꺼진 상태입니다. 프로젝트 루트에 실행 권한이 있는 check.sh를 만드세요(예시: hoon-harness README).")
print("완료. Claude Code를 다시 시작하면 훅이 켜집니다.")
