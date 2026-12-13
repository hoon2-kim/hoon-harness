"""install.py 검사: 빈 폴더·기존 설정·v0.3 설치본에 넣어 보고, 복사된 훅이 실제로 동작하는지 본다. 실패하면 종료 코드 1."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALL = ROOT / "install.py"
errors = []
HOOK = 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/{}"'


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


def load(project):
    return json.loads((project / ".claude" / "settings.json").read_text(encoding="utf-8"))


need(INSTALL.is_file(), "없음: install.py")
if not errors:
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)

        # 1. 빈 폴더에 설치
        p = base / "empty"
        p.mkdir()
        code, out = install(p)
        need(code == 0, f"빈 폴더 설치 실패 (exit {code}): {out[:200]}")
        need("git 저장소가 아니" in out, "git 저장소가 아닌 폴더인데 알리지 않음(브랜치·커밋·PR이 조용히 실패함)")
        g = base / "with-git"
        g.mkdir()
        subprocess.run(["git", "init", "-q", str(g)], check=True)
        _, gout = install(g)
        need("git 저장소가 아니" not in gout, "git 저장소인데 git 알림이 나옴")
        hooks_dir = p / ".claude" / "hooks"
        need(sorted(f.name for f in hooks_dir.glob("*.py")) == ["lint_file.py", "stop_check.py"],
             f".claude/hooks 훅은 lint_file, stop_check여야 함: {sorted(f.name for f in hooks_dir.glob('*.py'))}")
        need((hooks_dir / "VERSION").is_file(), "설치 후 없음: .claude/hooks/VERSION")
        need(sorted(f.stem for f in (p / ".claude" / "agents").glob("*.md")) == ["review", "test"], "에이전트 review, test가 설치되지 않음")
        sk = p / ".claude" / "skills"
        for f in ["spec/SKILL.md", "spec/template.md", "next/SKILL.md"]:
            need((sk / f).is_file(), f"설치 후 없음: .claude/skills/{f}")
        s = load(p)
        need(sorted(hook_commands(s)) == sorted([("PostToolUse", "Edit|Write|MultiEdit", HOOK.format("lint_file.py")),
                                                ("Stop", "", HOOK.format("stop_check.py"))]),
             f"훅 연결이 lint_file, stop_check 두 개가 아님: {hook_commands(s)}")
        deny = s.get("permissions", {}).get("deny", [])
        need("Read(**/.env)" in deny and "Bash(git reset --hard*)" in deny, f"deny 규칙이 들어가지 않음: {deny}")
        need("Bash(pnpm add*)" in s.get("permissions", {}).get("ask", []), "ask 규칙이 들어가지 않음")
        ignore = (p / ".gitignore").read_text(encoding="utf-8").splitlines()
        need(".env" in ignore, ".gitignore에 .env가 없음(자동 커밋이 비밀값을 올릴 수 있음)")
        need(".claude/hook-log.txt" not in ignore, ".gitignore에 더 이상 쓰지 않는 hook-log.txt 줄을 넣음")
        for line in [".claude/stop-retry.json", ".claude/stop-pass.txt", ".claude/hooks/__pycache__/"]:
            need(line in ignore, f".gitignore에 없음: {line}")
        need("check.sh" in out and "check-file.sh" in out, "check.sh·check-file.sh가 없을 때 안내가 없음")

        # 2. 두 번 설치해도 그대로
        before = ((p / ".claude" / "settings.json").read_text(encoding="utf-8"), (p / ".gitignore").read_text(encoding="utf-8"))
        code, _ = install(p)
        after = ((p / ".claude" / "settings.json").read_text(encoding="utf-8"), (p / ".gitignore").read_text(encoding="utf-8"))
        need(code == 0 and before == after, "두 번 설치하면 settings.json이나 .gitignore가 바뀜(중복)")

        # 2-1. 하네스 스킬은 다시 설치하면 원본으로 돌아오고, 사용자 스킬은 남는다
        if (sk / "next" / "SKILL.md").is_file():
            original = (sk / "next" / "SKILL.md").read_text(encoding="utf-8")
            (sk / "next" / "SKILL.md").write_text("고친 것", encoding="utf-8")
            (sk / "mine").mkdir()
            (sk / "mine" / "SKILL.md").write_text("내 스킬", encoding="utf-8")
            install(p)
            need((sk / "next" / "SKILL.md").read_text(encoding="utf-8") == original, "재설치해도 하네스 스킬이 원본으로 돌아오지 않음")
            need((sk / "mine" / "SKILL.md").is_file(), "재설치하면서 사용자 스킬이 사라짐")

        # 3. 설치된 lint_file이 프로젝트의 check-file.sh를 실제로 부름
        (p / "check-file.sh").write_text("#!/bin/sh\necho \"lint 실패: $1\"\nexit 1\n")
        (p / "check-file.sh").chmod(0o755)
        (p / "a.ts").write_text("x")
        r = subprocess.run([sys.executable, str(hooks_dir / "lint_file.py")], capture_output=True, text=True, cwd=p,
                           input=json.dumps({"hook_event_name": "PostToolUse", "tool_name": "Write", "tool_input": {"file_path": str(p / "a.ts")}}),
                           env={**os.environ, "CLAUDE_PROJECT_DIR": str(p)})
        need(r.returncode == 2 and "lint 실패" in r.stderr, f"설치된 lint_file이 check-file.sh 실패를 알리지 않음 (exit {r.returncode})")

        # 4. 기존 설정·고친 에이전트는 보존
        q = base / "existing"
        (q / ".claude" / "agents").mkdir(parents=True)
        mine = {"permissions": {"allow": ["Bash(npm test)"], "deny": ["Read(./secrets/**)", "Bash(git reset --hard*)"], "ask": ["Bash(rm *)", "Bash(pnpm add*)"]},
                "hooks": {"PreToolUse": [{"matcher": "Edit", "hooks": [{"type": "command", "command": "echo mine"}]}]}}
        (q / ".claude" / "settings.json").write_text(json.dumps(mine), encoding="utf-8")
        (q / ".claude" / "agents" / "review.md").write_text("내가 고친 review", encoding="utf-8")
        (q / ".gitignore").write_text("node_modules\n", encoding="utf-8")
        code, out = install(q)
        s = load(q)
        need(code == 0, f"기존 설정 폴더 설치 실패: {out[:200]}")
        need(s["permissions"]["allow"] == ["Bash(npm test)"], "기존 allow가 바뀜")
        need(s["permissions"]["deny"][:2] == mine["permissions"]["deny"], "기존 deny가 바뀌거나 순서가 바뀜")
        need(s["permissions"]["deny"].count("Bash(git reset --hard*)") == 1, "이미 있던 deny 규칙이 중복됨")
        need(s["permissions"]["ask"][:2] == mine["permissions"]["ask"], "기존 ask가 바뀌거나 순서가 바뀜")
        need(s["permissions"]["ask"].count("Bash(pnpm add*)") == 1, "이미 있던 ask 규칙이 중복됨")
        need(("PreToolUse", "Edit", "echo mine") in hook_commands(s), "기존 훅이 사라짐")
        need(len(hook_commands(s)) == 3, f"기존 1개 + 새 2개 = 3개여야 함, 실제 {len(hook_commands(s))}")
        need((q / ".claude" / "agents" / "review.md").read_text(encoding="utf-8") == "내가 고친 review", "고친 에이전트를 덮어씀")
        need("review.md" in out, "건너뛴 에이전트를 알리지 않음")
        need((q / ".gitignore").read_text(encoding="utf-8").startswith("node_modules\n"), "기존 .gitignore 내용이 바뀜")

        # 5. v0.3 설치본에서 업그레이드: 원본에 없는 하네스 훅 파일과 그 연결은 사라지고, 사용자 훅은 남는다
        u = base / "upgrade"
        (u / ".claude" / "hooks").mkdir(parents=True)
        (u / ".claude" / "hooks" / "block_delete.py").write_text("# old")
        (u / ".claude" / "hooks" / "guard_permissions.py").write_text("# old")
        old = {"hooks": {"PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": HOOK.format("block_delete.py")},
                                          {"type": "command", "command": "echo mine"}]},
            {"matcher": "Read", "hooks": [{"type": "command", "command": HOOK.format("guard_permissions.py")}]}]}}
        (u / ".claude" / "settings.json").write_text(json.dumps(old), encoding="utf-8")
        code, out = install(u)
        s = load(u)
        need(code == 0, f"업그레이드 설치 실패: {out[:200]}")
        need(not (u / ".claude" / "hooks" / "block_delete.py").exists(), "업그레이드 후 옛 block_delete.py가 남음")
        cmds = hook_commands(s)
        need(not any("block_delete" in c or "guard_permissions" in c for _, _, c in cmds), f"업그레이드 후 옛 훅 연결이 남음: {cmds}")
        need(("PreToolUse", "Bash", "echo mine") in cmds, "업그레이드하면서 사용자 훅이 사라짐")
        need(not any(g.get("matcher") == "Read" for g in s["hooks"].get("PreToolUse", [])), "비게 된 Read 그룹이 남음")

        # 6. 깨진 settings.json → 아무것도 안 바꾸고 실패
        r = base / "broken"
        (r / ".claude").mkdir(parents=True)
        (r / ".claude" / "settings.json").write_text("{ 깨짐", encoding="utf-8")
        code, _ = install(r)
        need(code == 1, f"깨진 settings.json에서 종료 코드 1이어야 함, 실제 {code}")
        need((r / ".claude" / "settings.json").read_text(encoding="utf-8") == "{ 깨짐", "깨진 settings.json을 덮어씀")
        need(not (r / ".claude" / "hooks").exists(), "settings.json이 깨졌는데 훅을 복사함")

        # 7. 없는 경로
        code, _ = install(base / "nope")
        need(code == 1, f"없는 경로에서 종료 코드 1이어야 함, 실제 {code}")

if errors:
    print("FAIL")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("PASS: 빈 폴더·재설치·기존 설정 보존·v0.3 업그레이드·깨진 설정·없는 경로, 설치된 lint 훅 동작 모두 통과")
