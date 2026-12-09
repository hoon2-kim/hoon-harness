"""요구사항→테스트 대응 검사. docs/SPEC.md 요구사항 표의 ID(R1, R2…)가 테스트 파일에 한 번 이상 나오는지 본다.

쓰는 법(프로젝트 루트에서): python3 .claude/skills/spec/coverage.py <테스트 폴더나 파일…>
예: NestJS → test src / Spring → src/test / Python → tests
빠진 ID가 있으면 목록을 출력하고 종료 코드 1. check.sh에 넣으면 Stop 훅이 이 조건을 매 응답 판정한다.
"""
import re
import sys
from pathlib import Path

SPEC = Path("docs/SPEC.md")
SKIP = {"node_modules", ".git", "dist", "build", "target", ".venv", "__pycache__"}

if len(sys.argv) < 2:
    print("쓰는 법: python3 .claude/skills/spec/coverage.py <테스트 폴더나 파일…>")
    sys.exit(1)
if not SPEC.is_file():
    print(f"FAIL: {SPEC}가 없음. /spec으로 먼저 만드세요")
    sys.exit(1)

# 요구사항 표의 첫 칸만 ID로 본다: | R3 | ... |
ids = re.findall(r"^\|\s*(R\d+)\s*\|", SPEC.read_text(encoding="utf-8"), re.M)
if not ids:
    print(f"FAIL: {SPEC} 요구사항 표에 R숫자 ID가 없음")
    sys.exit(1)

text = ""
for arg in sys.argv[1:]:
    p = Path(arg)
    files = [p] if p.is_file() else [f for f in p.rglob("*") if f.is_file() and not SKIP & set(f.parts)]
    text += "\n".join(f.read_text(encoding="utf-8", errors="ignore") for f in files)

# R1이 R10에 걸리지 않게 앞뒤가 영숫자가 아닐 때만 인정
missing = [i for i in ids if not re.search(rf"(?<![A-Za-z0-9]){i}(?!\d)", text)]
if missing:
    print(f"FAIL: 테스트가 없는 요구사항 {len(missing)}개: {', '.join(missing)}")
    print("테스트 이름에 ID를 넣으세요. 예: it('R2 로그인하면 access_token을 준다')")
    sys.exit(1)
print(f"PASS: 요구사항 {len(ids)}개 모두 테스트에 있음")
