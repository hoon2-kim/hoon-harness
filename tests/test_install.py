"""install.py 검사: 빈 폴더·기존 설정이 있는 폴더에 설치해 보고, 복사된 훅이 실제로 동작하는지 본다. 실패하면 종료 코드 1."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALL = ROOT / "install.py"
errors = []


def need(ok, msg):
    if not ok:
        errors.append(msg)


def install(target):
    p = subprocess.run([sys.executable, str(INSTALL), str(target)], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def hook_commands(settings):
    """(이벤트, matcher, 명령) 목록."""
    return [(ev, g.get("matcher", ""), h["command"])
            for ev, groups in settings.get("hooks", {}).items() for g in groups for h in g.get("hooks", [])]


def hook(project, script, event):
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project)}
    p = subprocess.run([sys.executable, str(project / ".claude" / "hooks" / script)], input=json.dumps(event),
                       capture_output=True, text=True, env=env, cwd=project)
    out = p.stdout.strip()
    return (json.loads(out) if out else {}).get("hookSpecificOutput", {}).get("permissionDecision")


need(INSTALL.is_file(), "없음: install.py")
if not errors:
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)

        # 1. 빈 폴더에 설치
        p = base / "empty"
        p.mkdir()
        code, out = install(p)
        need(code == 0, f"빈 폴더 설치 실패 (exit {code}): {out[:200]}")
        for f in ["block_delete.py", "guard_permissions.py", "log_install.py", "stop_check.py", "VERSION"]:
            need((p / ".claude" / "hooks" / f).is_file(), f"설치 후 없음: .claude/hooks/{f}")
        for a in ["plan", "test", "review", "record"]:
            need((p / ".claude" / "agents" / f"{a}.md").is_file(), f"설치 후 없음: .claude/agents/{a}.md")
        settings_file = p / ".claude" / "settings.json"
        settings = json.loads(settings_file.read_text(encoding="utf-8")) if settings_file.is_file() else {}
        cmds = hook_commands(settings)
        need(len(cmds) == 5, f"훅 연결 기대 5개, 실제 {len(cmds)}개: {cmds}")
        need(all('"$CLAUDE_PROJECT_DIR/.claude/hooks/' in c for _, _, c in cmds), f"훅 명령이 .claude/hooks를 가리키지 않음: {cmds}")
        need(("Stop", "", 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/stop_check.py"') in cmds, "Stop 훅 연결 없음")
        need(any(ev == "PreToolUse" and m == "Read" for ev, m, _ in cmds), "Read 훅 연결 없음")
        ignore = (p / ".gitignore").read_text(encoding="utf-8") if (p / ".gitignore").is_file() else ""
        for line in [".claude/hook-log.txt", ".claude/stop-pass.txt", ".claude/hooks/__pycache__/"]:
            need(line in ignore.splitlines(), f".gitignore에 없음: {line}")
        need("check.sh" in out, "check.sh가 없을 때 안내가 없음")

        # 2. 두 번 설치해도 그대로
        before = (settings_file.read_text(encoding="utf-8"), (p / ".gitignore").read_text(encoding="utf-8"))
        code, _ = install(p)
        after = (settings_file.read_text(encoding="utf-8"), (p / ".gitignore").read_text(encoding="utf-8"))
        need(code == 0 and before == after, "두 번 설치하면 settings.json이나 .gitignore가 바뀜(중복)")

        # 3. 복사된 훅이 실제로 동작 (guard_permissions는 같은 폴더의 block_delete를 import)
        bash = lambda c: {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": c}}
        need(hook(p, "guard_permissions.py", bash("git push -f")) == "deny", "설치된 guard_permissions가 git push -f를 막지 않음")
        need(hook(p, "block_delete.py", bash("rm -rf x")) == "deny", "설치된 block_delete가 rm -rf를 막지 않음")

        # 4. 기존 설정·고친 에이전트는 보존
        q = base / "existing"
        (q / ".claude" / "agents").mkdir(parents=True)
        mine = {"permissions": {"deny": ["Read(./.env)"]},
                "hooks": {"PreToolUse": [{"matcher": "Edit", "hooks": [{"type": "command", "command": "echo mine"}]}]}}
        (q / ".claude" / "settings.json").write_text(json.dumps(mine), encoding="utf-8")
        (q / ".claude" / "agents" / "plan.md").write_text("내가 고친 plan", encoding="utf-8")
        (q / ".gitignore").write_text("node_modules\n", encoding="utf-8")
        (q / "check.sh").write_text("#!/bin/sh\nexit 0\n")
        code, out = install(q)
        s = json.loads((q / ".claude" / "settings.json").read_text(encoding="utf-8"))
        need(code == 0, f"기존 설정 폴더 설치 실패: {out[:200]}")
        need(s.get("permissions") == mine["permissions"], "기존 permissions가 바뀜")
        need(("PreToolUse", "Edit", "echo mine") in hook_commands(s), "기존 훅이 사라짐")
        need(len(hook_commands(s)) == 6, f"기존 1개 + 새 5개 = 6개여야 함, 실제 {len(hook_commands(s))}")
        need((q / ".claude" / "agents" / "plan.md").read_text(encoding="utf-8") == "내가 고친 plan", "고친 에이전트를 덮어씀")
        need("plan.md" in out, "건너뛴 에이전트를 알리지 않음")
        need((q / ".gitignore").read_text(encoding="utf-8").startswith("node_modules\n"), "기존 .gitignore 내용이 바뀜")

        # 5. 깨진 settings.json → 아무것도 안 바꾸고 실패
        r = base / "broken"
        (r / ".claude").mkdir(parents=True)
        (r / ".claude" / "settings.json").write_text("{ 깨짐", encoding="utf-8")
        code, _ = install(r)
        need(code == 1, f"깨진 settings.json에서 종료 코드 1이어야 함, 실제 {code}")
        need((r / ".claude" / "settings.json").read_text(encoding="utf-8") == "{ 깨짐", "깨진 settings.json을 덮어씀")
        need(not (r / ".claude" / "hooks").exists(), "settings.json이 깨졌는데 훅을 복사함")

        # 6. 없는 경로
        code, _ = install(base / "nope")
        need(code == 1, f"없는 경로에서 종료 코드 1이어야 함, 실제 {code}")

if errors:
    print("FAIL")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("PASS: 빈 폴더·재설치·기존 설정 보존·깨진 설정·없는 경로, 설치된 훅 동작 모두 통과")
