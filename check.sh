#!/bin/sh
# hoon-harness 검사: 마켓플레이스 형식 검증 + 각 플러그인 검사. 하나라도 실패하면 종료 코드 1.
cd "$(dirname "$0")" || exit 1
status=0
echo "== claude plugin validate (marketplace)"
claude plugin validate . || status=1
echo "== tests/test_install.py"
python3 tests/test_install.py || status=1
for p in plugins/*/; do
  echo "== $p"
  "$p/check.sh" || status=1
done
exit $status
