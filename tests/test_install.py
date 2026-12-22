"""배포 방식 검사: 예전 install.py 명령이 대상 프로젝트를 건드리지 않고 멈추는지, plugins/core를 따로 복사한 전달본에서
등록된 두 훅이 실제로 프로젝트 검사를 부르는지 본다. 실제 Claude Code 세션은 띄우지 않는다. 실패하면 종료 코드 1."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALL = ROOT / "install.py"
CORE = ROOT / "plugins" / "core"
NO_CACHE = shutil.ignore_patterns("__pycache__", "*.pyc")
errors = []


def need(ok, msg):
    if not ok:
        errors.append(msg)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def snapshot(root):
    """root와 그 아래 모든 항목의 권한·수정 시각·내용. 파일이 생기거나 사라지거나 다시 쓰이면 달라진다."""
    return {str(p.relative_to(root)): (p.stat().st_mode, p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for p in [root, *root.rglob("*")]}


def copied_project(project):
    """0.11.2 복사 설치본과 같은 배치: 훅·스킬·에이전트 사본과 $CLAUDE_PROJECT_DIR 기준 훅 연결."""
    claude = project / ".claude"
    shutil.copytree(CORE / "scripts", claude / "hooks", ignore=NO_CACHE)
    shutil.copytree(CORE / "skills", claude / "skills", ignore=NO_CACHE)
    shutil.copytree(CORE / "agents", claude / "agents", ignore=NO_CACHE)
    write(claude / "hooks" / "VERSION", "0.11.2\n")
    hooks = (CORE / "hooks" / "hooks.json").read_text(encoding="utf-8")
    write(claude / "settings.json", hooks.replace("${CLAUDE_PLUGIN_ROOT}/scripts", "$CLAUDE_PROJECT_DIR/.claude/hooks"))
    write(project / ".gitignore", ".env\n.claude/hooks/__pycache__/\n")


def edited_project(project):
    copied_project(project)
    for rel in ["skills/next/SKILL.md", "skills/spec/template.md", "agents/review.md", "hooks/stop_check.py"]:
        write(project / ".claude" / rel, "내가 고친 내용\n")


def team_project(project):
    write(project / ".claude" / "settings.json", json.dumps({
        "permissions": {"allow": ["Bash(npm test)", "Bash(npx *)"], "deny": ["Read(./secrets/**)"], "ask": ["Bash(rm *)"]},
        "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo team", "timeout": 30}]}]}}))
    write(project / ".claude" / "skills" / "next" / "SKILL.md", "팀 next\n")
    write(project / ".claude" / "agents" / "review.md", "팀 review\n")
    write(project / ".claude" / "hooks" / "team.py", "# team hook\n")


def broken_project(project):
    write(project / ".claude" / "settings.json", "{ 깨짐")


def delivery_errors(plugin, project, runs):
    """전달본의 hooks.json에 적힌 명령을 그대로 실행하고, 두 프로젝트 검사가 각각 한 번 불렸는지 본다.
    훅은 통과해도 출력이 없으므로 프로젝트 검사가 밖에 남긴 호출 기록(이름|작업 폴더|인자)으로 판정한다."""
    found = []
    target = project / "src dir" / "a.ts"
    write(target, "x")
    for name in ["check.sh", "check-file.sh"]:
        write(project / name, f"#!/bin/sh\necho \"{name}|$(pwd -P)|$1\" >> '{runs}'\n")
        (project / name).chmod(0o755)
    before = snapshot(project)
    events = {"PostToolUse": {"hook_event_name": "PostToolUse", "tool_name": "Edit", "tool_input": {"file_path": str(target)}},
              "Stop": {"hook_event_name": "Stop", "session_id": "d", "stop_hook_active": False}}
    env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(plugin), "CLAUDE_PROJECT_DIR": str(project)}
    for event, groups in json.loads((plugin / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"].items():
        for hook in [h for g in groups for h in g["hooks"]]:
            r = subprocess.run(hook["command"], shell=True, capture_output=True, text=True, cwd=plugin.parent,
                               input=json.dumps(events[event]), env=env, timeout=60)
            if r.returncode or r.stdout or r.stderr:
                found.append(f"{event} 훅이 조용히 통과하지 않음 (exit {r.returncode}): {(r.stdout + r.stderr)[-200:]}")
    called = sorted(runs.read_text(encoding="utf-8").splitlines()) if runs.exists() else []
    real = project.resolve()
    want = sorted([f"check.sh|{real}|", f"check-file.sh|{real}|{real / 'src dir' / 'a.ts'}"])
    if called != want:
        found.append(f"프로젝트 검사가 한 번씩 불리지 않음: {called} != {want}")
    if snapshot(project) != before:
        found.append("훅이 프로젝트 파일이나 팀 설정을 바꿈")
    return found


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)

    # 1. 예전 설치 명령: 대상이 무엇이든 안내와 0이 아닌 종료 코드로 끝나고 아무것도 바꾸지 않는다
    kinds = {"빈 프로젝트": lambda p: None, "0.11.2 복사본": copied_project, "사용자가 고친 복사본": edited_project,
             "팀 설정": team_project, "깨진 settings.json": broken_project}
    outputs = set()
    for i, (kind, build) in enumerate(kinds.items()):
        project = base / f"legacy {i}"
        project.mkdir()
        build(project)
        before = snapshot(project)
        p = subprocess.run([sys.executable, "-B", str(INSTALL), str(project)], capture_output=True, text=True)
        out = p.stdout + p.stderr
        outputs.add(out)
        need(p.returncode != 0, f"{kind}: 설치하지 않았는데 종료 코드가 0임")
        need(all(w in out for w in ["--plugin-dir", "--settings", str(ROOT / "README.md")]), f"{kind}: 새 사용법과 README 안내가 없음: {out[:200]}")
        need(snapshot(project) == before, f"{kind}: 대상 프로젝트가 바뀜")
    p = subprocess.run([sys.executable, "-B", str(INSTALL), str(base / "없는 폴더")], capture_output=True, text=True)
    outputs.add(p.stdout + p.stderr)
    need(p.returncode != 0 and not (base / "없는 폴더").exists(), "없는 경로: 0이 아닌 종료 코드로 끝나고 폴더를 만들지 않아야 함")
    need(len(outputs) == 1, "대상 프로젝트의 상태에 따라 출력이 달라짐(대상을 읽지 않아야 함)")

    # 2. 전달본: 개발 폴더가 아닌 사본(공백이 든 경로)에서, 같은 이름의 팀 스킬·검토자가 있는 프로젝트의 검사를 부른다
    plugin = base / "고정 버전" / "core"
    shutil.copytree(CORE, plugin, ignore=NO_CACHE)
    project = base / "내 프로젝트"
    team_project(project)
    errors += [f"전달본: {e}" for e in delivery_errors(plugin, project, base / "runs")]
    need(not [*plugin.rglob("__pycache__"), *plugin.rglob("*.pyc")], "전달본에 캐시 파일이 있음")

    # 3. 공용 실행기가 빠진 전달본은 위와 같은 검사가 두 훅 모두에서 잡아내야 한다(개발 폴더의 실행기로 대신 통과하면 안 됨)
    broken = base / "실행기 누락" / "core"
    shutil.copytree(plugin, broken)
    (broken / "scripts" / "check_runner.py").unlink(missing_ok=True)
    project = base / "내 프로젝트 2"
    team_project(project)
    found = delivery_errors(broken, project, base / "runs2")
    need(sum("check_runner" in e for e in found) == 2 and not (base / "runs2").exists(),
         f"check_runner.py가 빠진 전달본의 실패를 두 훅에서 잡지 못함: {found}")

if errors:
    print("FAIL")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("PASS: 예전 설치 명령은 대상을 바꾸지 않고 중단, 전달본의 두 훅은 프로젝트 검사를 한 번씩 실행, 공용 실행기 누락은 실패로 검출")
