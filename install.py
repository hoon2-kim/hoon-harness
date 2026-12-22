"""예전 복사 설치 명령의 진입점. 0.12.0부터 설치도 갱신도 하지 않는다.
대상 프로젝트를 읽거나 쓰지 않고 안내만 stderr에 낸 뒤 종료 코드 1로 끝난다."""
import sys
from pathlib import Path

sys.exit(f"""설치하지 않았습니다. 복사 설치와 자동 갱신은 0.12.0에서 끝났고, 대상 프로젝트는 바뀌지 않았습니다.

이제 검증한 고정 버전 폴더를 필요한 세션에만 불러옵니다.
  CORE="/검증한/고정버전/core"
  claude --plugin-dir "$CORE" --settings "$CORE/permissions.json"

이미 복사 설치한 프로젝트에 플러그인을 겹쳐 켜면 훅이 두 번 돌 수 있습니다.
준비 방법과 기존 설치본의 전환: {Path(__file__).resolve().parent / "README.md"}""")
