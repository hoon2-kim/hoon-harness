"""core 검사: 파일 구조, 권한 규칙, 두 겹 루프 훅(lint_file: 파일마다, stop_check: 응답마다)의 동작을 본다. 실패하면 종료 코드 1."""
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
errors = []
# 테스트의 git은 임시 폴더만 다룬다. 바깥 셸의 GIT_* 변수(GIT_DIR·GIT_WORK_TREE·GIT_INDEX_FILE 등)와
# 사용자 전역·시스템 Git 설정(전역 core.hooksPath 훅 등)을 물려받지 않게, 이 프로세스와 모든 하위 실행에서 뺀다
for k in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[k]
os.environ.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)


def need(ok, msg):
    if not ok:
        errors.append(msg)


def run(script, event, project, limit=None):
    """훅 스크립트에 이벤트 JSON을 넣고 (종료 코드, 출력 JSON 또는 None, stderr)를 돌려준다.
    limit을 주면 공개 설정 없이 실행기의 내부 시간 제한만 짧게 바꿔 같은 스크립트를 돌린다."""
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
    cmd = [sys.executable, "-B", str(SCRIPTS / script)]
    if limit is not None:
        cmd = [sys.executable, "-B", "-c", "import runpy, sys; sys.path.insert(0, sys.argv[1]); import check_runner as c; "
               "c.STOP_TIMEOUT = c.LINT_TIMEOUT = float(sys.argv[3]); runpy.run_path(sys.argv[2], run_name='__main__')",
               str(SCRIPTS), str(SCRIPTS / script), str(limit)]
    try:
        p = subprocess.run(cmd, input=json.dumps(event), capture_output=True, text=True, env=env, cwd=project, timeout=60)
    except subprocess.TimeoutExpired:
        return None, {"_raw": "훅이 60초 안에 끝나지 않음"}, ""
    out = p.stdout.strip()
    try:
        return p.returncode, (json.loads(out) if out else None), p.stderr.strip()
    except ValueError:
        return p.returncode, {"_raw": out}, p.stderr.strip()


# ── 1. 구조 ──
manifest = ROOT / ".claude-plugin" / "plugin.json"
need(manifest.is_file(), "없음: .claude-plugin/plugin.json")
if manifest.is_file():
    m = json.loads(manifest.read_text(encoding="utf-8"))
    need(m.get("name") == "core", f"plugin.json name이 core가 아님: {m.get('name')}")
    need(len(m.get("description", "")) >= 20, "plugin.json description이 비었거나 너무 짧음")
need((ROOT / "README.md").is_file(), "없음: README.md")
agents = sorted(p.stem for p in (ROOT / "agents").glob("*.md"))
need(agents == ["review", "test"], f"에이전트는 review, test 두 개여야 함: {agents}")
skills = sorted(p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md"))
need(skills == ["next", "spec"], f"스킬은 next, spec 두 개여야 함: {skills}")
for name in skills:
    head = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8").split("---")[1] if skills else ""
    need(f"name: {name}" in head and "description:" in head, f"skills/{name}/SKILL.md frontmatter에 name·description이 없음")
# 파일을 쓰는 spec·next는 사용자가 /이름으로 부를 때만 돈다(Claude 자동 호출·예약 실행 제외)
# 전체 스테이징 명령이 없는지 본다. 문구 검사라 모델이 Git을 실제로 안 쓴다는 보장은 아니다
for name in ["spec", "next"]:
    body = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
    need("disable-model-invocation: true" in body.split("---")[1].splitlines(), f"skills/{name}: frontmatter에 disable-model-invocation: true 없음")
    for cmd in ["git add -A", "git add --all", "git add .", "git commit -a", "git commit --all", "/loop"]:
        need(cmd not in body, f"skills/{name}/SKILL.md에 남아 있음: {cmd}")
# 스킬은 함께 배포된 파일을 `${CLAUDE_SKILL_DIR}/<경로>` 코드 표기로 참조한다(복사 설치·플러그인 설치 모두에서 풀림).
# 백틱 안 경로만 실제 참조로 보고 그대로 존재해야 한다. 일반 설명 문장과 문장 끝 마침표는 검사하지 않는다
spec_refs = []
for name in skills:
    sd = ROOT / "skills" / name
    refs = re.findall(r"`\$\{CLAUDE_SKILL_DIR\}/([^`]+)`", (sd / "SKILL.md").read_text(encoding="utf-8"))
    for ref in refs:
        need((sd / ref).is_file(), f"skills/{name}/SKILL.md가 참조한 파일이 없음: {ref}")
    if name == "spec":
        spec_refs = refs
need("template.md" in spec_refs, "spec/SKILL.md가 배포 양식 `${CLAUDE_SKILL_DIR}/template.md`를 참조하지 않음")
next_skill = ROOT / "skills" / "next" / "SKILL.md"
if next_skill.is_file():
    nt = next_skill.read_text(encoding="utf-8")
    # 도구 실행은 프로젝트 관례를 따른다. Node 전용 문구(pnpm exec)는 요구하지 않고, 설치 승인은 위 ask 규칙 검사가 맡는다
    for word in ["assert를 지워서", "대화 이야기"]:
        need(word in nt, f"next/SKILL.md에 없음: {word}")
# 플러그인으로 불러오면 스킬은 /core:이름, 에이전트는 core:이름이다. 그 이름을 참조하는지, 옛 /next 안내가 남지 않았는지만 본다.
# 문자열 검사라 최종 리뷰를 실제로 넘기는지는 보장하지 않는다
spec_text, next_text = ((ROOT / "skills" / n / "SKILL.md").read_text(encoding="utf-8") for n in ["spec", "next"])
need("/core:next" in spec_text, "spec/SKILL.md에 /core:next 참조가 없음")
# 경로(docs/next, /next/…)는 빼고, 한글 조사가 바로 붙은 /next로도 잡도록 ASCII 기준으로 본다
need(not re.search(r"(?<![\w.])/next(?![\w/-])", spec_text, re.ASCII), "spec/SKILL.md가 플러그인에 없는 /next를 안내함")
need("core:review" in next_text, "next/SKILL.md에 core:review 참조가 없음")
scripts = {p.name for p in SCRIPTS.glob("*.py")}
need({"lint_file.py", "stop_check.py", "check_runner.py"} <= scripts, f"훅 스크립트와 공용 실행기가 없음: {sorted(scripts)}")

hooks_file = ROOT / "hooks" / "hooks.json"
need(hooks_file.is_file(), "없음: hooks/hooks.json")
wired = {}  # (이벤트, matcher) → 스크립트 이름 목록
timeouts = {}  # 스크립트 이름 → hooks.json timeout
if hooks_file.is_file():
    h = json.loads(hooks_file.read_text(encoding="utf-8"))
    for event, groups in h.get("hooks", {}).items():
        for g in groups:
            for hk in g.get("hooks", []):
                cmd = hk.get("command", "")
                need("${CLAUDE_PLUGIN_ROOT}" in cmd, f"훅 경로가 CLAUDE_PLUGIN_ROOT 기준이 아님: {cmd}")
                name = cmd.rsplit("/", 1)[-1].strip('"')
                need((SCRIPTS / name).is_file(), f"훅이 가리키는 스크립트 없음: {name}")
                wired.setdefault((event, g.get("matcher", "")), []).append(name)
                timeouts[name] = hk.get("timeout")
need(wired == {("PostToolUse", "Edit|Write|MultiEdit"): ["lint_file.py"], ("Stop", ""): ["stop_check.py"]},
     f"hooks.json 연결이 PostToolUse→lint_file, Stop→stop_check 두 개가 아님: {wired}")
# 훅 시간 한도에 걸리면 Claude Code가 출력을 버리므로, 내부 제한이 먼저 끝나고 정리·알림할 여유(10초 이상)를 둔다
try:
    sys.path.insert(0, str(SCRIPTS))
    sys.dont_write_bytecode = True
    import check_runner
    for name, internal in [("stop_check.py", check_runner.STOP_TIMEOUT), ("lint_file.py", check_runner.LINT_TIMEOUT)]:
        limit = timeouts.get(name)
        need(isinstance(limit, int) and limit - internal >= 10, f"hooks.json {name} timeout({limit})이 내부 제한({internal}초)보다 10초 이상 길어야 함")
    need(check_runner.TAIL_BYTES < 10000, "검사 출력은 Claude Code의 10,000자 상한보다 적게 남겨야 함")
except ImportError as e:
    need(False, f"scripts/check_runner.py를 읽지 못함: {e}")

# permissions.json은 `claude --settings`에 그대로 넘기는 파일이라 규칙이 permissions 아래에 있어야 한다. 규칙을 바꾸면 이 목록도 함께 바꾼다.
# 파일 구조와 규칙 목록만 본다. 실제 세션에서 차단하고 승인을 묻는지는 확인하지 않는다
RULES = {
    "deny": ["Read(**/.env)", "Bash(git push --force*)", "Bash(git push * --force*)", "Bash(git push -f*)", "Bash(git push * -f*)",
             "Bash(git push --mirror*)", "Bash(git push --delete*)", "Bash(git push * --delete*)", "Bash(git reset --hard*)",
             "Bash(git checkout -- *)", "Bash(git restore .)", "Bash(git branch -D*)", "Bash(git clean*)", "Bash(git stash drop*)",
             "Bash(git stash clear*)", "Bash(gh pr merge*)", "Bash(git push * main*)", "Bash(git push * master*)"],
    "ask": ["Bash(npm install *)", "Bash(npm i *)", "Bash(pnpm add*)", "Bash(pnpm dlx*)", "Bash(yarn add*)",
            "Bash(npx *)", "Bash(pip install*)", "Bash(uv add*)"],
}
perm_file = ROOT / "permissions.json"
settings = json.loads(perm_file.read_text(encoding="utf-8")) if perm_file.is_file() else {}
perms = settings.get("permissions", {})
need(set(settings) == {"permissions"} and set(perms) == set(RULES),
     f"permissions.json은 permissions 아래 deny·ask만 담아야 함: 최상위 {sorted(settings)}, permissions {sorted(perms)}")
for kind, rules in RULES.items():
    got = perms.get(kind, [])
    need(sorted(got) == sorted(rules), f"permissions.{kind} 규칙이 다름: 빠짐 {sorted(set(rules) - set(got))}, 추가 {sorted(set(got) - set(rules))}, {len(got)}개")

# 프로젝트 전용 값·문구가 섞이지 않았는지
for f in [p for p in ROOT.rglob("*") if p.is_file() and p.suffix in {".json", ".py", ".md"} and p.name != "test_hooks.py"]:
    t = f.read_text(encoding="utf-8")
    need("WebFetch(domain:" not in t and "apple.com" not in t and "check_page" not in t, f"프로젝트 전용 내용이 들어감: {f.relative_to(ROOT)}")

# ── 2. 훅 동작 ──
# 통과와 건너뛰기는 둘 다 무출력이라, 가짜 검사기가 남긴 호출 기록(runs)으로 실제 실행 여부를 가른다
def write_check(path, body):
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(0o755)


def calls(runs):
    return len(runs.read_text().splitlines()) if runs.exists() else 0


def gone(pid_file):
    """시간 초과·종료 신호로 정리된 검사의 백그라운드 자식이 끝났는가(고아는 init이 거두므로 잠깐 기다린다)."""
    if not pid_file.exists():
        return False
    pid = int(pid_file.read_text().split()[0])
    for _ in range(20):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.1)
    os.kill(pid, 9)  # 테스트가 남긴 프로세스는 치운다
    return False


def snapshot(git_dir):
    """.git 아래 모든 파일의 경로와 내용. 인덱스나 객체가 하나라도 생기거나 바뀌면 달라진다."""
    return {str(f.relative_to(git_dir)): f.read_bytes() for f in git_dir.rglob("*") if f.is_file()}


LONG = "i=0; while [ $i -lt 20000 ]; do echo \"line $i 길게 이어지는 검사 출력\"; i=$((i+1)); done; echo 'LAST_ERROR at a.ts:9'"
SLOW = "echo started; sleep 30 & echo $! > '{pid}'; wait"

if (SCRIPTS / "lint_file.py").is_file() and (SCRIPTS / "stop_check.py").is_file():
    # lint_file: 통과 무출력, 실패 exit 2 + stderr, 미검증·시간 초과는 exit 0 + systemMessage로 실패와 구분
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
        proj, runs = Path(tmp), Path(outside) / "runs"
        target = proj / "a.ts"
        target.write_text("x")

        def edit(path):
            return {"hook_event_name": "PostToolUse", "tool_name": "Edit", "tool_input": {"file_path": str(path)}}

        code, out, err = run("lint_file.py", edit(target), proj)
        need(code == 0 and out is None and not err, f"lint_file: check-file.sh 없으면 아무것도 안 해야 함 (exit {code}, {out})")

        cf = proj / "check-file.sh"
        write_check(cf, f"echo \"$1\" >> '{runs}'\nexit 0")
        code, out, err = run("lint_file.py", edit(target), proj)
        need(code == 0 and out is None and not err and calls(runs) == 1, f"lint_file: 통과면 무출력 exit 0, check-file.sh 1번 실행 (exit {code}, 실행 {calls(runs)})")
        need(runs.exists() and str(target) in runs.read_text(), "lint_file: check-file.sh에 고친 파일 경로를 넘기지 않음")

        write_check(cf, f"echo \"$1\" >> '{runs}'\necho 'no-unused-vars at a.ts:1'\nexit 1")
        code, out, err = run("lint_file.py", edit(target), proj)
        need(code == 2 and out is None and "no-unused-vars" in err and "a.ts" in err, f"lint_file: 실패면 exit 2와 stderr에 파일·검사 출력 (exit {code}, {out}, {err[:80]})")

        before = calls(runs)
        code, out, _ = run("lint_file.py", edit(Path(outside) / "other.ts"), proj)
        need(code == 0 and out is None and calls(runs) == before, "lint_file: 프로젝트 밖 파일은 검사하지 않아야 함")
        code, out, _ = run("lint_file.py", edit(proj / "없는파일.ts"), proj)
        need(code == 0 and out is None and calls(runs) == before, "lint_file: 대상 파일이 없으면 건너뛰어야 함")
        code, out, _ = run("lint_file.py", {"hook_event_name": "PostToolUse", "tool_name": "Edit", "tool_input": {}}, proj)
        need(code == 0 and out is None and calls(runs) == before, "lint_file: file_path가 없으면 건너뛰어야 함")

        # 긴 다중 행 출력: 앞을 버리고 마지막 오류·줄바꿈·잘림 표시를 남긴다
        write_check(cf, LONG + "\nexit 1")
        code, _, err = run("lint_file.py", edit(target), proj)
        need(code == 2 and "LAST_ERROR at a.ts:9" in err and "생략" in err and err.count("\n") > 10 and len(err) < 10000,
             f"lint_file: 긴 출력에서 마지막 오류·줄바꿈·잘림 표시를 남기고 줄여야 함 (exit {code}, 길이 {len(err)}, 끝 {err[-60:]!r})")

        # 실행 권한 없음: 검사 실패(exit 2)가 아니라 미검증으로 알린다
        write_check(cf, f"echo \"$1\" >> '{runs}'\nexit 1")
        cf.chmod(0o644)
        before = calls(runs)
        code, out, err = run("lint_file.py", edit(target), proj)
        msg = (out or {}).get("systemMessage", "")
        ctx = (out or {}).get("hookSpecificOutput", {}).get("additionalContext", "")
        need(code == 0 and "미검증" in msg and "a.ts" in msg and "미검증" in ctx and calls(runs) == before and not err,
             f"lint_file: 실행 불가는 exit 0과 미검증 systemMessage (exit {code}, {out}, {err[:80]})")

        # 시간 초과: 하위 프로세스까지 정리하고 미검증으로 알린다(일반 lint 오류와 구분)
        pid = Path(outside) / "lint.pid"
        write_check(cf, SLOW.format(pid=pid))
        t0 = time.time()
        code, out, err = run("lint_file.py", edit(target), proj, limit=1)
        took = time.time() - t0
        msg = (out or {}).get("systemMessage", "")
        need(code == 0 and "시간" in msg and "미검증" in msg and "started" in msg and not err and took < 10,
             f"lint_file: 시간 초과는 exit 0과 systemMessage (exit {code}, {took:.1f}초, {out}, {err[:80]})")
        need(gone(pid), "lint_file: 시간 초과 뒤 check-file.sh의 자식 프로세스가 계속 돈다")
        need(not (proj / ".claude").exists(), "lint_file: 프로젝트에 .claude/ 상태 파일을 만들면 안 됨")

    # stop_check: 상태 없이 매번 실행한다. 실패는 stop_hook_active가 false일 때만 막는다
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
        proj, runs = Path(tmp), Path(outside) / "runs"
        chk = proj / "check.sh"

        def stop(session, active, limit=None):
            return run("stop_check.py", {"hook_event_name": "Stop", "session_id": session, "stop_hook_active": active}, proj, limit)

        code, out, err = stop("t", False)
        need(code == 0 and out is None and not err, f"stop_check: check.sh 없으면 아무것도 안 해야 함 (exit {code}, {out})")
        need(not (proj / ".claude").exists(), "stop_check: check.sh가 없는데 .claude/를 만듦")

        write_check(chk, f"echo x >> '{runs}'\nexit 0")
        code, out, err = stop("t", False)
        need(code == 0 and out is None and not err and calls(runs) == 1, f"stop_check: 통과면 무출력 exit 0, 1번 실행 (exit {code}, {out}, 실행 {calls(runs)})")
        stop("t", False)
        need(calls(runs) == 2, f"stop_check: 같은 입력으로 다시 끝내도 다시 검사해야 함(비Git), 실행 {calls(runs)}번")

        # 세션 교대: A(false) → B(false) → A(true) → B(true) → A(새 false)
        write_check(chk, f"echo x >> '{runs}'\necho '첫줄'\necho '실패 원인 R3'\nexit 1")
        before = calls(runs)
        seq = [stop(s, a) for s, a in [("A", False), ("B", False), ("A", True), ("B", True), ("A", False)]]
        kinds = [("block" if (o or {}).get("decision") == "block" else "msg" if "systemMessage" in (o or {}) else o) for _, o, _ in seq]
        need(kinds == ["block", "block", "msg", "msg", "block"], f"stop_check: 세션 교대 시 false만 막고 true는 알리기만 해야 함: {kinds}")
        need(all(c == 0 for c, _, _ in seq) and calls(runs) == before + 5, f"stop_check: 교대 호출마다 검사하고 exit 0이어야 함: {[c for c, _, _ in seq]}, 실행 {calls(runs) - before}")
        reason = (seq[0][1] or {}).get("reason", "")
        need("실패 원인 R3" in reason and "첫줄\n" in reason, f"stop_check: block reason에 줄바꿈을 지킨 검사 출력이 있어야 함: {reason!r}")
        need("실패 원인 R3" in (seq[2][1] or {}).get("systemMessage", ""), "stop_check: true에서 실패가 남으면 systemMessage에 원인을 담아야 함")

        # true에서 고친 뒤 통과: 다시 검사해 조용히 끝난다
        write_check(chk, f"echo x >> '{runs}'\nexit 0")
        before = calls(runs)
        code, out, _ = stop("A", True)
        need(code == 0 and out is None and calls(runs) == before + 1, f"stop_check: true에서 고친 뒤에는 다시 검사해 통과해야 함 ({out}, 실행 {calls(runs) - before})")

        # 긴 다중 행 출력
        write_check(chk, LONG + "\nexit 1")
        _, out, _ = stop("t", False)
        reason = (out or {}).get("reason", "")
        need("LAST_ERROR at a.ts:9" in reason and "생략" in reason and reason.count("\n") > 10 and len(reason) < 10000,
             f"stop_check: 긴 출력에서 마지막 오류·줄바꿈·잘림 표시를 남기고 줄여야 함 (길이 {len(reason)}, 끝 {reason[-60:]!r})")

        # 실행 권한 없음: 차단 없이 원인을 알린다(미검증)
        write_check(chk, f"echo x >> '{runs}'\nexit 1")
        chk.chmod(0o644)
        before = calls(runs)
        code, out, err = stop("t", False)
        msg = (out or {}).get("systemMessage", "")
        need(code == 0 and (out or {}).get("decision") is None and "미검증" in msg and "ermission" in msg and calls(runs) == before,
             f"stop_check: 실행 불가는 차단 없이 원인 담은 systemMessage (exit {code}, {out}, {err[:120]})")

        # 시간 초과: 하위 검사를 정리하고 차단 없이 알린다
        pid = Path(outside) / "stop.pid"
        write_check(chk, SLOW.format(pid=pid))
        t0 = time.time()
        code, out, err = stop("t", False, limit=1)
        took = time.time() - t0
        msg = (out or {}).get("systemMessage", "")
        need(code == 0 and (out or {}).get("decision") is None and "시간" in msg and "started" in msg and took < 10,
             f"stop_check: 시간 초과는 차단 없이 systemMessage (exit {code}, {took:.1f}초, {out}, {err[:120]})")
        need(gone(pid), "stop_check: 시간 초과 뒤 check.sh의 자식 프로세스가 계속 돈다")
        need(not (proj / ".claude").exists(), "stop_check: 프로젝트에 .claude/ 상태 파일을 만들면 안 됨")

    # 바깥에서 훅을 끝낼 때(종료 신호): 기다리던 검사와 그 자식을 정리하고, 통과(exit 0)로 보이지 않게 같은 신호로 끝난다
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
        proj = Path(tmp)
        (proj / "a.ts").write_text("x")
        cases = [("stop_check.py", "check.sh", {"hook_event_name": "Stop", "session_id": "s", "stop_hook_active": False}),
                 ("lint_file.py", "check-file.sh", {"hook_event_name": "PostToolUse", "tool_name": "Edit", "tool_input": {"file_path": str(proj / "a.ts")}})]
        for script, check, event in cases:
            for sig in (signal.SIGTERM, signal.SIGINT):
                pid = Path(outside) / f"{script}.{sig}.pid"
                write_check(proj / check, SLOW.format(pid=pid))
                h = subprocess.Popen([sys.executable, "-B", str(SCRIPTS / script)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, cwd=proj, env={**os.environ, "CLAUDE_PROJECT_DIR": str(proj)})
                h.stdin.write(json.dumps(event))
                h.stdin.close()
                for _ in range(100):  # 검사가 자식을 띄울 때까지
                    if pid.exists():
                        break
                    time.sleep(0.05)
                h.send_signal(sig)
                try:
                    code = h.wait(10)
                except subprocess.TimeoutExpired:
                    h.kill()
                    code = "10초 넘게 안 끝남"
                out = h.stdout.read()
                need(code == -sig and not out, f"{script}: {signal.Signals(sig).name}를 받으면 같은 신호로 끝나야 함 (exit {code}, {out[:80]!r})")
                need(gone(pid), f"{script}: {signal.Signals(sig).name}로 훅이 끝난 뒤 검사의 자식 프로세스가 계속 돈다")
                (proj / check).unlink()

    # Git 저장소: 통과 기록으로 건너뛰지 않고, 무시된 입력 변화도 잡고, 인덱스·객체를 건드리지 않는다
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
        proj, runs = Path(tmp), Path(outside) / "runs"
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q"], cwd=proj, check=True)
        (proj / ".gitignore").write_text("input.txt\n.claude/stop-pass.txt\n.claude/stop-retry.json\n")
        (proj / "a.txt").write_text("1")
        subprocess.run([*git, "add", ".gitignore", "a.txt"], cwd=proj, check=True)
        subprocess.run([*git, "commit", "-qm", "init"], cwd=proj, check=True)
        (proj / "new.txt").write_text("추적 안 된 파일")
        (proj / "input.txt").write_text("ok")
        # 예전 버전이 남긴 상태 파일: 읽지도 지우지도 않는다
        (proj / ".claude").mkdir()
        old_state = {"stop-pass.txt": b"0123456789abcdef\n", "stop-retry.json": b'{"session": "s", "count": 3}'}
        for name, data in old_state.items():
            (proj / ".claude" / name).write_bytes(data)
        write_check(proj / "check.sh", f"echo x >> '{runs}'\ngrep -q ok input.txt || {{ echo '입력 깨짐'; exit 1; }}")
        before_git = snapshot(proj / ".git")

        def stop_git(active=False):
            return run("stop_check.py", {"hook_event_name": "Stop", "session_id": "g", "stop_hook_active": active}, proj)

        stop_git()
        _, out, _ = stop_git()
        need(out is None and calls(runs) == 2, f"stop_check: Git에서도 같은 입력이면 매번 검사해야 함, 실행 {calls(runs)}번")
        (proj / "input.txt").write_text("bad")
        _, out, _ = stop_git()
        need((out or {}).get("decision") == "block" and "입력 깨짐" in out.get("reason", ""),
             f"stop_check: 무시된 입력만 바뀌어 실패해도 막아야 함: {out}")
        need(snapshot(proj / ".git") == before_git, "stop_check: 훅이 .git의 인덱스나 객체를 추가·변경함")
        for name, data in old_state.items():
            state = proj / ".claude" / name
            need(state.is_file() and state.read_bytes() == data, f"stop_check: 옛 상태 파일 {name}을 바꾸거나 지움")
        need(sorted(p.name for p in (proj / ".claude").iterdir()) == sorted(old_state), "stop_check: .claude/에 새 상태 파일을 씀")

# review는 읽기 전용: frontmatter의 tools 선언(쉼표 목록 한 줄)이 정확히 Read·Grep·Glob인지 본다. 순서·공백은 무관.
# 중복·여러 줄 이어 쓰기처럼 이 형식으로 판단할 수 없는 선언은 실패. 배포 설정 검사일 뿐, 실제 세션 권한이나 모델 행동을 보장하지 않는다
rv = [line.rstrip() for line in (ROOT / "agents" / "review.md").read_text(encoding="utf-8").splitlines()]
fm = rv[1:rv.index("---", 1)] if rv[:1] == ["---"] and "---" in rv[1:] else []
at = [i for i, line in enumerate(fm) if ":" in line and line.split(":", 1)[0].strip() == "tools"]
decl = [fm[i] for i in at]
continued = bool(at) and at[0] + 1 < len(fm) and fm[at[0] + 1][:1].isspace()
need(len(at) == 1 and not continued and sorted(t.strip() for t in decl[0].split(":", 1)[1].split(",")) == ["Glob", "Grep", "Read"],
     f"review frontmatter의 tools가 정확히 Read, Grep, Glob 한 줄이 아님: {decl}")

# ── 3. 요구사항 ID는 TASKS·커밋·review에만: 테스트 이름에 ID를 강제하는 coverage.py는 뺐다 ──
# 응답마다 도는 check.sh에 넣으면 아직 안 만든 요구사항 때문에 계속 실패해 ID 끼워 넣기 압력만 생겼다
need(not (ROOT / "skills" / "spec" / "coverage.py").exists(), "skills/spec/coverage.py가 남아 있음")
for rel in ["skills/spec/SKILL.md", "skills/spec/template.md", "skills/next/SKILL.md"]:
    body = (ROOT / rel).read_text(encoding="utf-8") if (ROOT / rel).is_file() else ""  # 없는 파일은 위 참조 검사가 알린다
    for word in ["coverage.py", "테스트 이름에 ID"]:
        need(word not in body, f"{rel}에 남아 있음: {word}")

if errors:
    print("FAIL")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("PASS: 구조·권한 규칙, lint_file(파일마다)·stop_check(응답마다)의 통과·실패·미검증·시간 초과·종료 신호와 세션 교대 모두 통과")
