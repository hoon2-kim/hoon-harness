"""core 검사: 파일 구조, 권한 규칙, 두 겹 루프 훅(lint_file: 파일마다, stop_check: 응답마다)의 동작을 본다. 실패하면 종료 코드 1."""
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
    """훅 스크립트에 이벤트 JSON을 넣고 (종료 코드, 출력 JSON 또는 None, stderr)를 돌려준다."""
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
    p = subprocess.run([sys.executable, str(SCRIPTS / script)], input=json.dumps(event),
                       capture_output=True, text=True, env=env, cwd=project)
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
# 단계별 effort: 기능당 한 번인 판단(spec, review)은 high, 반복되고 check.sh가 받치는 next는 medium
for rel, level in [("skills/spec/SKILL.md", "high"), ("skills/next/SKILL.md", "medium"), ("agents/review.md", "high")]:
    f = ROOT / rel
    head = f.read_text(encoding="utf-8").split("---")[1] if f.is_file() else ""
    need(f"effort: {level}" in head.splitlines(), f"{rel} frontmatter에 effort: {level} 없음")
spec_dir = ROOT / "skills" / "spec"
if (spec_dir / "template.md").is_file():
    need("## 설계" in (spec_dir / "template.md").read_text(encoding="utf-8"), "spec/template.md에 '## 설계' 칸이 없음")
    need("설계 논의" in (spec_dir / "SKILL.md").read_text(encoding="utf-8"), "spec/SKILL.md에 설계 논의 단계가 없음")
next_skill = ROOT / "skills" / "next" / "SKILL.md"
if next_skill.is_file():
    nt = next_skill.read_text(encoding="utf-8")
    for word in ["git commit", "gh pr create", "머지는 하지 않는다", "자동 커밋 끔", "assert를 지워서", "대화 이야기", "pnpm exec"]:
        need(word in nt, f"next/SKILL.md에 없음: {word}")
scripts = sorted(p.name for p in SCRIPTS.glob("*.py"))
need(scripts == ["lint_file.py", "stop_check.py"], f"훅 스크립트는 lint_file, stop_check 두 개여야 함: {scripts}")

hooks_file = ROOT / "hooks" / "hooks.json"
need(hooks_file.is_file(), "없음: hooks/hooks.json")
wired = {}  # (이벤트, matcher) → 스크립트 이름 목록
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
need(wired == {("PostToolUse", "Edit|Write|MultiEdit"): ["lint_file.py"], ("Stop", ""): ["stop_check.py"]},
     f"hooks.json 연결이 PostToolUse→lint_file, Stop→stop_check 두 개가 아님: {wired}")

perm_file = ROOT / "permissions.json"
deny = json.loads(perm_file.read_text(encoding="utf-8")).get("deny", []) if perm_file.is_file() else []
for rule in ["Read(**/.env)", "Bash(git push --force*)", "Bash(git push * -f*)", "Bash(git reset --hard*)", "Bash(git clean*)",
             "Bash(gh pr merge*)", "Bash(git push * main*)", "Bash(git push * master*)"]:
    need(rule in deny, f"permissions.json deny에 없음: {rule}")
ask = json.loads(perm_file.read_text(encoding="utf-8")).get("ask", []) if perm_file.is_file() else []
for rule in ["Bash(npm install *)", "Bash(npm i *)", "Bash(pnpm add*)", "Bash(pnpm dlx*)", "Bash(yarn add*)",
             "Bash(npx *)", "Bash(pip install*)", "Bash(uv add*)"]:
    need(rule in ask, f"permissions.json ask에 없음(패키지 설치는 승인 필요): {rule}")

# 프로젝트 전용 값·문구가 섞이지 않았는지
for f in [p for p in ROOT.rglob("*") if p.is_file() and p.suffix in {".json", ".py", ".md"} and p.name != "test_hooks.py"]:
    t = f.read_text(encoding="utf-8")
    need("WebFetch(domain:" not in t and "apple.com" not in t and "check_page" not in t, f"프로젝트 전용 내용이 들어감: {f.relative_to(ROOT)}")

# ── 2. 훅 동작 ──
if not errors:
    # lint_file: 프로젝트의 check-file.sh를 고친 파일 하나에 돌리고, 실패면 exit 2 + stderr로 Claude에게 알린다
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
        proj, runs = Path(tmp), Path(outside) / "runs"
        target = proj / "a.ts"
        target.write_text("x")

        def edit(path):
            return {"hook_event_name": "PostToolUse", "tool_name": "Edit", "tool_input": {"file_path": str(path)}}

        def count():
            return len(runs.read_text().splitlines()) if runs.exists() else 0

        code, out, err = run("lint_file.py", edit(target), proj)
        need(code == 0 and out is None, f"lint_file: check-file.sh 없으면 아무것도 안 해야 함 (exit {code}, {out})")

        cf = proj / "check-file.sh"
        cf.write_text(f"#!/bin/sh\necho \"$1\" >> '{runs}'\nexit 0\n")
        cf.chmod(0o755)
        code, _, _ = run("lint_file.py", edit(target), proj)
        need(code == 0 and count() == 1, f"lint_file: 통과면 exit 0, check-file.sh 1번 실행 (exit {code}, 실행 {count()})")
        need(runs.exists() and str(target) in runs.read_text(), "lint_file: check-file.sh에 고친 파일 경로를 넘기지 않음")

        cf.write_text(f"#!/bin/sh\necho \"$1\" >> '{runs}'\necho 'no-unused-vars at a.ts:1'\nexit 1\n")
        code, _, err = run("lint_file.py", edit(target), proj)
        need(code == 2 and "no-unused-vars" in err, f"lint_file: 실패면 exit 2와 stderr에 검사 출력 (exit {code}, {err[:80]})")

        before = count()
        code, _, _ = run("lint_file.py", edit(Path(outside) / "other.ts"), proj)
        need(code == 0 and count() == before, "lint_file: 프로젝트 밖 파일은 검사하지 않아야 함")
        code, _, _ = run("lint_file.py", {"hook_event_name": "PostToolUse", "tool_name": "Edit", "tool_input": {}}, proj)
        need(code == 0 and count() == before, "lint_file: file_path가 없으면 건너뛰어야 함")
        need(not (proj / ".claude" / "hook-log.txt").exists(), "lint_file: hook-log.txt를 쓰면 안 됨(세션 기록과 중복)")

    # stop_check: check.sh 없으면 관여 안 함, 실패면 block, 통과면 없음
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp)
        stop = {"hook_event_name": "Stop", "session_id": "t", "stop_hook_active": False}
        _, out, _ = run("stop_check.py", stop, proj)
        need(out is None, f"stop_check: check.sh 없는 프로젝트에서 출력이 있음: {out}")
        chk = proj / "check.sh"
        for body, want in [("exit 1", "block"), ("exit 0", None)]:
            chk.write_text(f"#!/bin/sh\necho test\n{body}\n")
            chk.chmod(0o755)
            _, out, _ = run("stop_check.py", stop, proj)
            need((out or {}).get("decision") == want, f"stop_check [{body}] 기대 {want}, 실제 {out}")
        need(not (proj / ".claude" / "hook-log.txt").exists(), "stop_check: hook-log.txt를 쓰면 안 됨(세션 기록과 중복)")

        # 재시도 3번을 넘기면 종료는 허용하되, 실패한 채 끝난다는 사실을 사용자 화면(systemMessage)에 알린다
        chk.write_text("#!/bin/sh\necho R3 실패\nexit 1\n")
        gave_up = {"hook_event_name": "Stop", "session_id": "giveup", "stop_hook_active": True}
        outs = [run("stop_check.py", gave_up, proj)[1] for _ in range(4)]
        last = outs[-1] or {}
        need([(o or {}).get("decision") for o in outs[:3]] == ["block"] * 3, f"stop_check: 처음 3번은 막아야 함: {outs[:3]}")
        need(last.get("decision") is None and "R3 실패" in last.get("systemMessage", ""),
             f"stop_check: 재시도 초과 시 막지 않고 systemMessage로 알려야 함: {last}")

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
        # 훅 상태 파일을 .gitignore에 넣은 프로젝트(흔한 경우)에서도 지문이 잡혀야 한다
        (proj / ".gitignore").write_text(".claude/stop-pass.txt\n.claude/stop-retry.json\n")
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

# 테스트는 "호출 성공"이 아니라 결과를 확인: 인수 조건(원천)과 review(뒷단) 두 곳
tpl = (ROOT / "skills" / "spec" / "template.md").read_text(encoding="utf-8")
need("바뀐 값" in tpl and "그대로" in tpl, "template 인수 조건에 '바뀐 값'과 실패 시 '그대로' 예시가 없음")
need("호출 여부만" in (ROOT / "agents" / "review.md").read_text(encoding="utf-8"), "review에 약한 테스트(호출 여부만) 지적 줄이 없음")

# 브랜치·커밋·PR은 실무 관례: 레포 규칙 먼저, 커밋·PR에 작업 번호 없이 한글, PR 본문은 리뷰어용
nt = (ROOT / "skills" / "next" / "SKILL.md").read_text(encoding="utf-8")
for word in ["T<n>", "검사: ./check.sh exit 0"]:
    need(word not in nt, f"next/SKILL.md에 옛 커밋 형식이 남아 있음: {word}")
for word in ["pull_request_template", "defaultBranchRef", "## 리뷰 포인트", "## 확인하지 못한 것", "feat(api): 할 일 생성 API 추가"]:
    need(word in nt, f"next/SKILL.md에 없음: {word}")
need("git switch -c" in (ROOT / "skills" / "spec" / "SKILL.md").read_text(encoding="utf-8"), "spec/SKILL.md가 기능 브랜치를 만들지 않음")

# PR 크기: 기획(spec)에서 작게 정하고, PR 열기 전(next)에 변경량을 재고, 본문으로 커밋별 읽기를 안내
for word in ["## 커밋별로 보기", "--shortstat", "400줄"]:
    need(word in nt, f"next/SKILL.md에 없음: {word}")
st = (ROOT / "skills" / "spec" / "SKILL.md").read_text(encoding="utf-8")
need("400줄" in st and "3~5개" in st, "spec/SKILL.md에 PR 크기 기준(작업 3~5개, 400줄)이 없음")

# ── 3. 요구사항 ID는 TASKS·커밋·review에만: 테스트 이름에 ID를 강제하는 coverage.py는 뺐다 ──
# 응답마다 도는 check.sh에 넣으면 아직 안 만든 요구사항 때문에 계속 실패해 ID 끼워 넣기 압력만 생겼다
need(not (ROOT / "skills" / "spec" / "coverage.py").exists(), "skills/spec/coverage.py가 남아 있음")
for rel in ["skills/spec/SKILL.md", "skills/spec/template.md", "skills/next/SKILL.md"]:
    body = (ROOT / rel).read_text(encoding="utf-8")
    for word in ["coverage.py", "테스트 이름에 ID"]:
        need(word not in body, f"{rel}에 남아 있음: {word}")

if errors:
    print("FAIL")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("PASS: 구조·권한 규칙, lint_file(파일마다), stop_check(응답마다·건너뛰기) 모두 통과")
