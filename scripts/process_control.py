#!/usr/bin/env python3
"""Run a command in an OS process container and retain subprocess.run semantics."""
import os
import signal
import subprocess
import sys

# 평가 도구가 받는 값의 상한. 하한만 있으면 자릿수를 잘못 넣은 값(예: 1e9초)이 "사실상 제한 없음"으로
# 통과한다. 한 호출의 시간 제한은 1시간, 사례별 반복은 20회까지다.
MAX_TIMEOUT_SECONDS = 3600
MAX_REPEAT = 20


def _drain_after_kill(process, original_timeout):
    """Bound pipe draining if an escaped process still holds a pipe open."""
    try:
        return process.communicate(timeout=1)
    except subprocess.TimeoutExpired as exc:
        # POSIX communicate has no background reader threads. Preserve any
        # partial bytes reported by communicate and stop waiting for escaped FDs.
        for stream in (process.stdout, process.stderr):
            if stream is not None:
                stream.close()
        process.wait(timeout=1)
        return exc.output if exc.output is not None else original_timeout.output, \
            exc.stderr if exc.stderr is not None else original_timeout.stderr


def _kill_group(process):
    """프로세스 그룹에 SIGKILL을 보낸다. 그룹이 이미 없으면 넘어간다.

    macOS는 그룹에 종료된(좀비) 프로세스만 남아 있으면 ESRCH가 아니라 EPERM을 돌려준다. 직접 자식이
    이미 끝난 뒤의 EPERM은 그 경우로 보고 넘어간다. 넘기지 않으면 시간 초과가 PermissionError로 바뀌어
    호출자가 시간 초과로 분류하지 못한다. 직접 자식이 아직 살아 있는데 EPERM이면 실제로 끝내지 못한
    것이므로 그대로 던진다.
    """
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        if process.poll() is None:
            raise


def run(command, *, cwd, stdin, capture_output, text, encoding, errors, timeout, env=None):
    if sys.platform == "win32":
        import windows_job
        return windows_job.run(command, cwd=cwd, stdin=stdin, capture_output=capture_output,
                               text=text, encoding=encoding, errors=errors, timeout=timeout, env=env)
    if os.name != "posix":
        raise OSError("process containment is not supported on this platform")
    process = subprocess.Popen(command, cwd=cwd, stdin=stdin,
                               stdout=subprocess.PIPE if capture_output else None,
                               stderr=subprocess.PIPE if capture_output else None,
                               text=text, encoding=encoding, errors=errors, start_new_session=True, env=env)
    try:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as original_timeout:
            _kill_group(process)
            stdout, stderr = _drain_after_kill(process, original_timeout)
            raise subprocess.TimeoutExpired(command, timeout, output=stdout, stderr=stderr)
        return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
    finally:
        # Clear remaining group members after normal exit too.
        _kill_group(process)
