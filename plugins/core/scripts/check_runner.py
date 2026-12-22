"""두 훅(stop_check, lint_file)이 함께 쓰는 검사 실행기. 이벤트에 연결하지 않는다.
프로젝트 검사 스크립트를 시간 제한 안에서 돌리고, 출력은 읽는 동안 끝부분만 남긴다."""
import os
import signal
import subprocess
import sys
import threading

# Claude Code는 훅 timeout에 걸린 훅의 출력을 버린다. hooks.json timeout(Stop 600초, PostToolUse 60초)보다
# 짧게 끝내 하위 프로세스 정리(최대 약 4초)와 알림을 보낼 여유를 둔다. 기존 연결에 timeout이 없으면 기본값도 600초다
STOP_TIMEOUT = 540
LINT_TIMEOUT = 45
# systemMessage·additionalContext는 10,000자를 넘으면 앞 2,000자만 미리 보여 마지막 오류가 가려진다
TAIL_BYTES = 6000


# 훅이 바깥에서 끝날 때(Claude Code 중단·종료, 터미널 닫힘) 받는 일반 종료 신호
SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)


class _Stopped(Exception):
    pass


def _on_signal(signum, frame):
    for s in SIGNALS:  # 정리(최대 약 2초)는 끝까지 한다
        signal.signal(s, signal.SIG_IGN)
    raise _Stopped(signum)


def _stop_group(p):
    """검사와 그 자식(같은 프로세스 그룹)을 끝낸다. SIGTERM 뒤 2초 안에 안 끝나면 SIGKILL."""
    try:
        os.killpg(p.pid, signal.SIGTERM)
        try:
            p.wait(2)
        except subprocess.TimeoutExpired:
            pass
        os.killpg(p.pid, signal.SIGKILL)  # SIGTERM을 무시하거나 늦게 끝나는 자식까지
    except (ProcessLookupError, PermissionError):  # 그룹이 이미 비었다(macOS는 좀비만 남으면 EPERM)
        pass
    p.wait()


def run(root, args, timeout):
    """(종료 코드 또는 시간 초과면 None, 출력 끝부분)을 돌려준다. 실행 자체가 안 되면 OSError를 그대로 올린다.
    기다리는 동안 종료 신호를 받으면 검사를 정리하고 같은 신호로 끝난다(통과·실패 결과를 내지 않는다)."""
    old = {s: signal.signal(s, _on_signal) for s in SIGNALS}
    p = None
    try:
        # 새 세션(프로세스 그룹)으로 띄워야 셸이 낳은 자식까지 한 번에 끝낼 수 있다
        p = subprocess.Popen(args, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, start_new_session=True)
        tail = bytearray()
        dropped = [0]

        def read():
            for chunk in iter(lambda: p.stdout.read1(65536), b""):
                tail.extend(chunk)
                if len(tail) > TAIL_BYTES:
                    dropped[0] += len(tail) - TAIL_BYTES
                    del tail[:-TAIL_BYTES]

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        try:
            code = p.wait(timeout)
        except subprocess.TimeoutExpired:
            code = None
            _stop_group(p)
        # 검사가 띄워 둔 백그라운드 프로세스가 파이프를 쥐고 있어도 오래 기다리지 않는다
        reader.join(2)
    except _Stopped as e:
        if p is not None:
            _stop_group(p)
        # 통과(0)로 보이지 않게, 기본 동작으로 되돌린 같은 신호로 끝난다
        signal.signal(e.args[0], signal.SIG_DFL)
        os.kill(os.getpid(), e.args[0])
        sys.exit(128 + e.args[0])  # 신호가 바로 닿지 않는 경우의 대비
    finally:
        for s, h in old.items():
            signal.signal(s, h)
    text = bytes(tail).decode("utf-8", "replace").lstrip("\ufffd").rstrip()
    if dropped[0]:
        text = f"…(앞부분 {dropped[0]}바이트 생략)\n{text}"
    return code, text
