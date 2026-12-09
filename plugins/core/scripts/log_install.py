"""PreToolUse(Bash) 훅: 설치 명령이면 막지 않고 .claude/danger-log.txt에 기록만 남긴다."""
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from block_delete import PREFIXES, segments

# 패키지 관리자 → 설치를 뜻하는 하위 명령
INSTALLERS = {
    "pip": {"install"}, "pip3": {"install"}, "pipx": {"install"}, "uv": {"add", "pip"},
    "npm": {"install", "i", "add", "ci"}, "yarn": {"add", "install", "global"}, "pnpm": {"add", "install", "i"},
    "brew": {"install", "reinstall"}, "apt": {"install"}, "apt-get": {"install"},
    "gem": {"install"}, "cargo": {"install"}, "go": {"install"}, "conda": {"install"}, "port": {"install"},
}


def is_install(seg):
    i = 0
    while i < len(seg) and (os.path.basename(seg[i]) in PREFIXES or seg[i].startswith("-") or re.match(r"^\w+=", seg[i])):
        i += 1
    if i >= len(seg):
        return False
    name, rest = os.path.basename(seg[i]), seg[i + 1:]
    # python3 -m pip install …
    if re.fullmatch(r"python[\d.]*", name) and rest[:2] == ["-m", "pip"]:
        name, rest = "pip", rest[2:]
    words = [w for w in rest if not w.startswith("-")]
    return bool(words) and words[0] in INSTALLERS.get(name, set())


def check(cmd):
    try:
        return any(is_install(seg) for seg in segments(cmd))
    except ValueError:
        return bool(re.search(r"\b(install|add)\b", cmd))


if __name__ == "__main__":
    command = json.load(sys.stdin).get("tool_input", {}).get("command", "")
    if check(command):
        root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
        (root / ".claude").mkdir(exist_ok=True)
        with (root / ".claude" / "danger-log.txt").open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} 설치 명령 | {' '.join(command.split())}\n")
