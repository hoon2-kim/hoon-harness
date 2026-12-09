#!/bin/sh
# core 플러그인 검사: 플러그인 형식 검증과 훅 동작 검사. 하나라도 실패하면 종료 코드 1.
cd "$(dirname "$0")" || exit 1
status=0
echo "== claude plugin validate"
claude plugin validate . || status=1
echo "== tests/test_hooks.py"
python3 tests/test_hooks.py || status=1
exit $status
