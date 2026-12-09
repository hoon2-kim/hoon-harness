"""core 플러그인 검사: 플러그인 파일이 있는지, 훅 스크립트가 입력마다 기대한 결정을 내는지 본다. 실패하면 종료 코드 1."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
errors = []


def need(ok, msg):
    if not ok:
        errors.append(msg)


def run(script, event, project):
    """훅 스크립트에 이벤트 JSON을 넣고 (종료 코드, 출력 JSON 또는 None)을 돌려준다."""
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
    p = subprocess.run([sys.executable, str(SCRIPTS / script)], input=json.dumps(event),
                       capture_output=True, text=True, env=env, cwd=project)
    out = p.stdout.strip()
    try:
        return p.returncode, (json.loads(out) if out else None), p.stderr.strip()
    except ValueError:
        return p.returncode, {"_raw": out}, p.stderr.strip()


def decision(out):
    return (out or {}).get("hookSpecificOutput", {}).get("permissionDecision")


# ── 1. 플러그인 구조 ──
manifest = ROOT / ".claude-plugin" / "plugin.json"
need(manifest.is_file(), "없음: .claude-plugin/plugin.json")
if manifest.is_file():
    m = json.loads(manifest.read_text(encoding="utf-8"))
    need(m.get("name") == "core", f"plugin.json name이 core가 아님: {m.get('name')}")
    need(len(m.get("description", "")) >= 20, "plugin.json description이 비었거나 너무 짧음")
need((ROOT / "README.md").is_file(), "없음: README.md")
for a in ["plan", "record", "review", "test"]:
    need((ROOT / "agents" / f"{a}.md").is_file(), f"없음: agents/{a}.md")

hooks_file = ROOT / "hooks" / "hooks.json"
need(hooks_file.is_file(), "없음: hooks/hooks.json")
wired = {}  # (이벤트, matcher) → 스크립트 이름 목록
if hooks_file.is_file():
    h = json.loads(hooks_file.read_text(encoding="utf-8"))
    need("hooks" in h, "hooks.json에 최상위 'hooks' 키 없음")
    for event, groups in h.get("hooks", {}).items():
        for g in groups:
            for hk in g.get("hooks", []):
                cmd = hk.get("command", "")
                need("${CLAUDE_PLUGIN_ROOT}" in cmd, f"훅 경로가 CLAUDE_PLUGIN_ROOT 기준이 아님: {cmd}")
                name = cmd.rsplit("/", 1)[-1].strip('"')
                need((SCRIPTS / name).is_file(), f"훅이 가리키는 스크립트 없음: {name}")
                wired.setdefault((event, g.get("matcher", "")), []).append(name)
for key, script in [(("PreToolUse", "Bash"), "block_delete.py"), (("PreToolUse", "Bash"), "log_install.py"),
                    (("PreToolUse", "Bash"), "guard_permissions.py"), (("PreToolUse", "Read"), "guard_permissions.py"),
                    (("Stop", ""), "stop_check.py")]:
    need(script in wired.get(key, []), f"hooks.json 연결 없음: {key[0]}[{key[1] or '전체'}] → {script}")

# 프로젝트 전용 값이 들어가지 않았는지
for f in [p for p in ROOT.rglob("*") if p.is_file() and p.suffix in {".json", ".py"} and p.name != "test_hooks.py"]:
    t = f.read_text(encoding="utf-8")
    need("WebFetch(domain:" not in t and "apple.com" not in t, f"프로젝트 전용 도메인이 들어감: {f.relative_to(ROOT)}")
for f in list((ROOT / "agents").glob("*.md")) + [ROOT / "README.md"]:
    t = f.read_text(encoding="utf-8") if f.is_file() else ""
    need("analysis" not in t and "check_page" not in t, f"회사 분석 전용 문구가 남음: {f.relative_to(ROOT)}")

# ── 2. 훅 동작 ──
if not errors:
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp)
        (proj / ".claude").mkdir()

        def bash(cmd):
            return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}}

        # 권한 규칙 훅: 명령 → 기대 결정 (None = 관여하지 않음)
        GUARD = [
            ("git push --force origin main", "deny"), ("git push -f", "deny"), ("git push origin +main", "deny"),
            ("git push --mirror", "deny"), ("git push origin --delete feat", "deny"), ("git push origin :feat", "deny"),
            ("git push --force-with-lease", "deny"), ("sudo git push -f", "deny"),
            ("ls && git reset --hard HEAD~1", "deny"), ("git checkout -- a.txt", "deny"), ("git checkout .", "deny"),
            ("git restore .", "deny"), ("git branch -D feat", "deny"), ("git stash drop", "deny"),
            ("git stash clear", "deny"), ("git clean -fd", "deny"), ("dd if=/dev/zero of=x", "deny"),
            ("mkfs.ext4 /dev/sda1", "deny"), ("shred -u secret", "deny"),
            ("cat .env", "deny"), ("cat ./config/.env", "deny"), ("grep KEY .env | head", "deny"),
            ("git stash pop", "ask"), ("git stash apply stash@{0}", "ask"),
            ("git stash", "allow"), ("git stash push -m wip", "allow"), ("git stash save wip", "allow"),
            ("git stash && curl -s example.com", None),  # 허용 명령 뒤에 붙은 다른 명령까지 자동 허용하면 안 됨
            ("git stash && git stash pop", "ask"), ("git -C sub push -f", "deny"),
            ("git status", None), ("git push origin main", None), ("git checkout main", None),
            ("git branch -d old", None), ("cat .env.example", None), ("ls -la", None),
            ("git restore a.txt", None), ("echo dd mkfs shred", None),
        ]
        for cmd, want in GUARD:
            code, out, err = run("guard_permissions.py", bash(cmd), proj)
            got = decision(out)
            need(code == 0 and got == want, f"guard_permissions [{cmd}] 기대 {want}, 실제 {got} (exit {code}) {err[:80]}")

        for path, want in [("/x/.env", "deny"), ("/x/.env.example", None), ("/x/a.py", None)]:
            code, out, _ = run("guard_permissions.py", {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": path}}, proj)
            need(decision(out) == want, f"guard_permissions Read {path} 기대 {want}, 실제 {decision(out)}")

        # 삭제 차단 훅 (원래 동작 유지)
        for cmd, want in [("rm -rf build", "deny"), ("rm a.txt", "deny"), ("git rm --cached x", None), ("ls", None)]:
            _, out, _ = run("block_delete.py", bash(cmd), proj)
            need(decision(out) == want, f"block_delete [{cmd}] 기대 {want}, 실제 {decision(out)}")

        # 설치 기록 훅: 막지 않고 프로젝트 .claude/danger-log.txt에 남김
        log = proj / ".claude" / "danger-log.txt"
        for cmd, logged in [("git status", False), ("pip install requests", True), ("npm i -D left-pad", True)]:
            before = log.read_text(encoding="utf-8") if log.exists() else ""
            _, out, _ = run("log_install.py", bash(cmd), proj)
            after = log.read_text(encoding="utf-8") if log.exists() else ""
            need(out is None, f"log_install [{cmd}]이 출력을 냄(막으면 안 됨)")
            need((cmd in after and cmd not in before) == logged, f"log_install [{cmd}] 기록 기대 {logged}")

        # Stop 훅: check.sh 없으면 관여 안 함, 실패면 block, 통과면 없음
        stop = {"hook_event_name": "Stop", "session_id": "t", "stop_hook_active": False}
        _, out, _ = run("stop_check.py", stop, proj)
        need(out is None, f"stop_check: check.sh 없는 프로젝트에서 출력이 있음: {out}")
        chk = proj / "check.sh"
        for body, want in [("exit 1", "block"), ("exit 0", None)]:
            chk.write_text(f"#!/bin/sh\necho test\n{body}\n")
            chk.chmod(0o755)
            _, out, _ = run("stop_check.py", stop, proj)
            need((out or {}).get("decision") == want, f"stop_check [{body}] 기대 {want}, 실제 {out}")

    # Stop 건너뛰기: git 레포에서 마지막 통과 뒤 바뀐 게 없으면 check.sh를 돌리지 않는다
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
        proj, runs = Path(tmp), Path(outside) / "runs"  # 실행 횟수 파일은 프로젝트 밖에 둬야 지문이 안 바뀜

        def write_check(code):
            (proj / "check.sh").write_text(f"#!/bin/sh\necho x >> '{runs}'\nexit {code}\n")
            (proj / "check.sh").chmod(0o755)

        def stop_runs():
            _, out, _ = run("stop_check.py", {"hook_event_name": "Stop", "session_id": "s", "stop_hook_active": False}, proj)
            return out, (len(runs.read_text().splitlines()) if runs.exists() else 0)

        # ④ git 레포가 아니면 매번 실행
        write_check(0)
        stop_runs()
        _, n = stop_runs()
        need(n == 2, f"stop_check 건너뛰기 ④: git 아닌 폴더에서 매번 실행해야 함, 실행 {n}번")

        subprocess.run(["git", "init", "-q"], cwd=proj, check=True)
        (proj / "a.txt").write_text("1")
        # 훅 로그를 .gitignore에 넣은 프로젝트(흔한 경우)에서도 지문이 잡혀야 한다
        (proj / ".gitignore").write_text(".claude/hook-log.txt\n.claude/stop-pass.txt\n")
        runs.unlink()
        stop_runs()  # 첫 통과 → 지문 저장
        _, n = stop_runs()
        need(n == 1, f"stop_check 건너뛰기 ①: 통과 뒤 변경 없으면 건너뛰어야 함, 실행 {n}번")
        (proj / "a.txt").write_text("2")
        _, n = stop_runs()
        need(n == 2, f"stop_check 건너뛰기 ②: 파일을 고치면 다시 돌아야 함, 실행 {n}번")

        # ③ 실패한 상태는 변경이 없어도 매번 실행
        write_check(1)
        stop_runs()
        out, n = stop_runs()
        need(n == 4 and (out or {}).get("decision") == "block", f"stop_check 건너뛰기 ③: 실패 상태는 매번 돌아야 함, 실행 {n}번, {out}")

if errors:
    print("FAIL")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("PASS: 구조, 권한 훅 사례, 삭제·설치·Stop 훅 모두 통과")
