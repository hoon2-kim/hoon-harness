"""PreToolUse(Bash) 훅: 파일·폴더를 통째로 지우는 명령이면 실행을 막고 이유를 돌려준다."""
import json
import os
import re
import shlex
import sys

DELETE_CMDS = {"rm", "rmdir", "unlink"}
# 뒤에 오는 단어를 실제 명령으로 실행하는 앞붙임 명령
PREFIXES = {"sudo", "env", "command", "nohup", "time", "xargs", "exec", "rtk", "bypass"}
SEPARATORS = {";", "&&", "||", "|", "&", "(", ")", "\n"}


def segments(cmd):
    """명령을 ; && || | 등으로 나눈 토큰 묶음 목록."""
    lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    seg = []
    for tok in lex:
        if tok in SEPARATORS or set(tok) <= set(";&|()"):
            if seg:
                yield seg
            seg = []
        else:
            seg.append(tok)
    if seg:
        yield seg


def reason_for(seg):
    i = 0
    # 앞붙임 명령과 그 옵션(-u root 같은 것), VAR=값 형태를 건너뛴다
    while i < len(seg) and (os.path.basename(seg[i]) in PREFIXES or seg[i].startswith("-") or re.match(r"^\w+=", seg[i])):
        i += 1
    if i >= len(seg):
        return None
    name = os.path.basename(seg[i])
    if name in DELETE_CMDS:
        return f"'{name}' 명령은 파일이나 폴더를 지웁니다"
    if name == "find" and "-delete" in seg[i:]:
        return "'find … -delete'는 찾은 파일을 모두 지웁니다"
    if name == "git" and "clean" in seg[i + 1:i + 2]:
        return "'git clean'은 추적되지 않는 파일을 지웁니다"
    if name == "git" and "rm" in seg[i + 1:i + 2] and "--cached" not in seg:
        return "'git rm'은 작업 폴더의 파일도 지웁니다"
    return None


def check(cmd):
    try:
        for seg in segments(cmd):
            r = reason_for(seg)
            if r:
                return r
        return None
    except ValueError:
        # 따옴표가 닫히지 않아 쪼갤 수 없으면 단어 단위로 대충 찾는다
        if re.search(r"(^|[\s;&|(/])(rm|rmdir|unlink)(\s|$)|\s-delete\b|\bgit\s+clean\b", cmd):
            return "명령을 해석할 수 없고, 지우는 표현이 들어 있습니다"
        return None


if __name__ == "__main__":
    command = json.load(sys.stdin).get("tool_input", {}).get("command", "")
    reason = check(command)
    if reason:
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": f"삭제 차단 훅: {reason}. 실행하지 않았습니다. 꼭 지워야 하면 사용자가 직접 실행하세요. 명령: {command}",
            }
        }, ensure_ascii=False))
