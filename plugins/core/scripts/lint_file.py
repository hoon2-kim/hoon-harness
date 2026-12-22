"""PostToolUse(Edit|Write|MultiEdit) 훅: 안쪽 루프. 고친 파일 하나를 프로젝트의 check-file.sh로 바로 검사한다.
실패하면 출력을 stderr로 내고 exit 2 → Claude가 보고 고친다. check-file.sh가 없는 프로젝트에서는 아무것도 하지 않는다.
실행 불가·시간 초과는 lint 실패가 아니라 미검증이므로 exit 0과 systemMessage(사용자), additionalContext(Claude)로 알린다.
어떤 파일을 어떻게 검사할지(확장자, eslint·ruff 등)는 check-file.sh가 정한다."""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # 설치본의 .claude/hooks/에 __pycache__를 만들지 않는다
import check_runner  # noqa: E402  같은 폴더의 공용 실행기

root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
script = root / "check-file.sh"
if not script.is_file():
    sys.exit(0)

event = json.load(sys.stdin)
path = event.get("tool_input", {}).get("file_path")
if not path:
    sys.exit(0)
target = Path(path).resolve()
# 프로젝트 밖 파일(메모, 다른 레포)은 이 프로젝트의 규칙으로 검사하지 않는다
if root not in target.parents or not target.is_file():
    sys.exit(0)
rel = target.relative_to(root)


def unverified(note):
    print(json.dumps({"systemMessage": note,
                      "hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note}}, ensure_ascii=False))
    sys.exit(0)


try:
    code, output = check_runner.run(root, ["./check-file.sh", str(target)], check_runner.LINT_TIMEOUT)
except OSError as e:
    unverified(f"check-file.sh를 실행하지 못해 {rel} 파일을 검사하지 않았습니다(미검증): {e}. 실행 권한(chmod +x)과 첫 줄(#!/bin/sh)을 확인하세요.")
if code is None:
    unverified(f"check-file.sh가 {rel} 검사에서 시간 제한 {check_runner.LINT_TIMEOUT}초를 넘겨 중단했습니다(시간 초과, 미검증). lint 오류가 아닙니다. 마지막 출력:\n{output}")
if code != 0:
    print(f"check-file.sh가 {rel}에서 실패했습니다(종료 코드 {code}). 고친 뒤 계속하세요.\n{output}", file=sys.stderr)
    sys.exit(2)
