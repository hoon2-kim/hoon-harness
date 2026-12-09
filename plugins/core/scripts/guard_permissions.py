"""PreToolUse(Bash, Read) 훅: 프로젝트 settings.json의 기본 권한 규칙(deny·ask·allow)을 플러그인에서 같은 효과로 건다.

플러그인은 permissions를 담지 못해서, 같은 규칙을 훅의 permissionDecision으로 낸다.
- deny: .env 읽기, 강제·삭제 push, 작업 내용을 되돌릴 수 없게 지우는 git 명령, dd·mkfs·shred
- ask: git stash pop·apply
- allow: git stash, git stash push·save (명령 전체가 이것뿐일 때만)
rm·rmdir·find -delete는 block_delete.py가 막으므로 여기서 다루지 않는다.
"""
import json
import os
import re
import sys

from block_delete import PREFIXES, segments

RANK = {None: 0, "allow": 1, "ask": 2, "deny": 3}
GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}


def strip_prefix(seg):
    """sudo, env, VAR=값 같은 앞붙임을 건너뛴 위치."""
    i = 0
    while i < len(seg) and (os.path.basename(seg[i]) in PREFIXES or seg[i].startswith("-") or re.match(r"^\w+=", seg[i])):
        i += 1
    return i


def git_sub(args):
    """git 전역 옵션(-C 경로 등)을 건너뛰고 (하위 명령, 나머지 인자)."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in GIT_OPTS_WITH_VALUE else 1
    return (args[i], args[i + 1:]) if i < len(args) else (None, [])


def is_env_file(tok):
    return os.path.basename(tok.strip("'\"<>")) == ".env"


def judge_git(sub, rest):
    if sub == "push":
        for a in rest:
            short = a.startswith("-") and not a.startswith("--")
            if a.startswith("--force") or (short and "f" in a[1:]):
                return "deny", "강제 push(--force, -f)는 원격 기록을 덮어씁니다"
            if a in ("--mirror", "--delete") or (short and "d" in a[1:]):
                return "deny", "원격 브랜치를 지우거나 통째로 맞추는 push입니다"
            if not a.startswith("-") and (a.startswith("+") or a.startswith(":")):
                return "deny", "+refspec·:refspec push는 원격을 덮어쓰거나 지웁니다"
        return None, ""
    if sub == "reset" and "--hard" in rest:
        return "deny", "'git reset --hard'는 커밋하지 않은 변경을 버립니다"
    if sub == "checkout" and ("--" in rest or "." in rest):
        return "deny", "'git checkout -- …/.'은 작업 중인 변경을 버립니다"
    if sub == "restore" and "." in rest:
        return "deny", "'git restore .'은 작업 중인 변경을 모두 버립니다"
    if sub == "branch" and "-D" in rest:
        return "deny", "'git branch -D'는 병합되지 않은 브랜치도 지웁니다"
    if sub == "clean":
        return "deny", "'git clean'은 추적되지 않는 파일을 지웁니다"
    if sub == "stash":
        action = next((a for a in rest if not a.startswith("-")), None)
        if action in ("drop", "clear"):
            return "deny", f"'git stash {action}'는 보관한 변경을 지웁니다"
        if action in ("pop", "apply"):
            return "ask", f"'git stash {action}'는 작업 폴더에 변경을 덮어씁니다"
        if action in (None, "push", "save"):
            return "allow", "변경을 보관만 하는 명령입니다"
    return None, ""


def judge_segment(seg):
    i = strip_prefix(seg)
    if i >= len(seg):
        return None, ""
    name, args = os.path.basename(seg[i]), seg[i + 1:]
    if any(is_env_file(a) for a in args):
        return "deny", ".env 파일에는 비밀 값이 있어 명령으로 읽거나 다루지 않습니다"
    if name in ("dd", "shred") or name.startswith("mkfs"):
        return "deny", f"'{name}'은 디스크나 파일 내용을 되돌릴 수 없게 덮어씁니다"
    if name == "git":
        return judge_git(*git_sub(args))
    return None, ""


def judge_bash(cmd):
    try:
        results = [judge_segment(s) for s in segments(cmd)]
    except ValueError:
        # 따옴표가 닫히지 않아 쪼갤 수 없으면, 위험 표현이 보일 때만 사용자에게 묻는다
        if re.search(r"\.env\b(?!\.)|--force|\breset\s+--hard\b|\bmkfs|\bshred\b", cmd):
            return "ask", "명령을 해석할 수 없고, 위험한 표현이 들어 있습니다"
        return None, ""
    if not results:
        return None, ""
    worst = max(results, key=lambda r: RANK[r[0]])
    # allow는 명령 전체가 허용 대상일 때만 낸다: 'git stash && curl …'의 curl까지 자동 허용하지 않도록
    if worst[0] == "allow" and any(r[0] != "allow" for r in results):
        return None, ""
    return worst


def main():
    event = json.load(sys.stdin)
    tool, inp = event.get("tool_name"), event.get("tool_input", {})
    if tool == "Read":
        decision, reason = ("deny", ".env 파일에는 비밀 값이 있어 읽지 않습니다") if is_env_file(inp.get("file_path", "")) else (None, "")
        target = inp.get("file_path", "")
    elif tool == "Bash":
        target = inp.get("command", "")
        decision, reason = judge_bash(target)
    else:
        return
    if decision:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": f"권한 규칙 훅(code-assistant-kit): {reason}. 대상: {target}",
        }}, ensure_ascii=False))


if __name__ == "__main__":
    main()
