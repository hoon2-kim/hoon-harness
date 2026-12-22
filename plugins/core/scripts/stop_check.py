"""Stop 훅: 응답을 끝낼 때마다 프로젝트의 check.sh를 돌려 결과만 전달한다. 상태 파일·Git·캐시를 쓰지 않는다.
- check.sh 없음: 아무것도 하지 않는다. 통과(0): 조용히 끝낸다.
- 실패: stop_hook_active가 false면 이유와 함께 한 번 막는다. true면(이 훅이든 다른 Stop 훅이든 이미 이어 가는 중)
  다시 검사하되 막지 않고 사용자에게 알린다. 그래서 한 응답을 이어 가게 하는 것은 최대 한 번이다.
- 실행 불가·시간 초과: 검사 결과가 없으므로(미검증) 막지 않고 사용자에게 알린다."""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # 설치본의 .claude/hooks/에 __pycache__를 만들지 않는다
import check_runner  # noqa: E402  같은 폴더의 공용 실행기

# 플러그인으로 설치되면 스크립트 위치가 프로젝트 밖이라, 프로젝트는 CLAUDE_PROJECT_DIR(없으면 현재 폴더)로 찾는다
root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
if not (root / "check.sh").is_file():
    sys.exit(0)
event = json.load(sys.stdin)


def reply(**fields):
    """stdout에는 JSON 하나만 낸다. 검사 출력은 문자열 안에만 들어간다."""
    print(json.dumps(fields, ensure_ascii=False))
    sys.exit(0)


try:
    code, output = check_runner.run(root, ["./check.sh"], check_runner.STOP_TIMEOUT)
except OSError as e:
    reply(systemMessage=f"check.sh를 실행하지 못해 검사하지 않았습니다(미검증): {e}. 실행 권한(chmod +x)과 첫 줄(#!/bin/sh)을 확인하세요.")
if code is None:
    reply(systemMessage=f"check.sh가 시간 제한 {check_runner.STOP_TIMEOUT}초 안에 끝나지 않아 중단했습니다(시간 초과, 미검증). 마지막 출력:\n{output}")
if code == 0:
    sys.exit(0)
if not event.get("stop_hook_active"):
    reply(decision="block", reason=f"검사 명령(./check.sh)이 종료 코드 {code}로 실패했습니다. 요청 범위에서 수정이 허용된 문제만 고치고, 그 밖의 실패는 원인과 영향을 보고하세요. 검사 출력:\n{output}")
reply(systemMessage=f"check.sh가 여전히 실패합니다(종료 코드 {code}). 이미 한 번 이어 갔으므로 종료를 막지 않습니다. 검사 출력:\n{output}")
