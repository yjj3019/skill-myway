import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import process_control
import windows_job

# Fixtures only use the standard library. Avoid Windows virtualenv redirectors
# at every generation, which measure interpreter startup rather than containment.
FIXTURE_PYTHON = windows_job.bootstrap_python() if sys.platform == "win32" else sys.executable


def measure_startup():
    """이 PC에서 Python 하나를 띄우는 데 걸리는 초. 부하가 걸리면 평소의 몇 배가 된다."""
    begin = time.monotonic()
    try:
        subprocess.run([FIXTURE_PYTHON, "-I", "-S", "-B", "-c", "pass"], stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return 2.0
    return max(time.monotonic() - begin, 0.5)


class ProcessControl(unittest.TestCase):
    # 이 시험들이 확인하는 것은 격리 동작이지 시작 속도가 아니다. 시간 제한은 멈춤을 잡는 안전장치라서
    # 정상 경로는 제한까지 가지 않는다. 제한이 짧으면 PC에 다른 작업이 돌 때 시작만으로 시험이 실패한다
    # (논리 CPU 8개에 부하 12개를 걸었을 때 10초 제한 시험 40회 중 38회가 시간 초과였다).
    @classmethod
    def setUpClass(cls):
        cls.startup = measure_startup()

    def _limits(self):
        """시험이 처음 제한을 쓸 때 시작 시간을 다시 잰다. 클래스 시작 때 잰 값 뒤에 부하가 늘어도 따라간다."""
        if "_cached_limits" not in self.__dict__:
            startup = max(self.startup, measure_startup())
            # 정상 경로가 제한까지 가지 않는 시험의 멈춤 방지 시간과,
            # 시간 초과가 나야 끝나는 시험의 제한(프로세스 4단을 띄울 시간은 주되 이 시간만큼은 기다린다).
            self._cached_limits = (max(60, int(20 * startup)), max(20, int(12 * startup)), startup)
        return self._cached_limits

    @property
    def guard(self):
        return self._limits()[0]

    @property
    def expected_timeout(self):
        return self._limits()[1]

    def run_guarded(self, command, **kwargs):
        """정상 경로의 호출. 제한에 걸리면 부하 탓인지 격리 결함인지 가를 수 있게 값을 밝혀 실패시킨다."""
        limit, _, startup = self._limits()
        try:
            return process_control.run(command, timeout=limit, **kwargs)
        except subprocess.TimeoutExpired as error:
            self.fail(f"{limit}초 안에 끝나지 않았다(이 PC의 Python 시작 {startup:.1f}초). "
                      "PC에 다른 작업이 도는지 먼저 확인하고, 아니면 호출이 후손을 기다리는 결함을 의심한다")

    def test_drain_after_kill_bounds_escaped_pipe_wait(self):
        process = mock.MagicMock()
        original = subprocess.TimeoutExpired("command", 1, output=b"partial", stderr=b"warning")
        process.communicate.side_effect = subprocess.TimeoutExpired("command", 1, output=b"more")
        stdout, stderr = process_control._drain_after_kill(process, original)
        self.assertEqual((stdout, stderr), (b"more", b"warning"))
        process.communicate.assert_called_once_with(timeout=1)
        process.stdout.close.assert_called_once()
        process.stderr.close.assert_called_once()
        process.wait.assert_called_once_with(timeout=1)

    def kill_group_with(self, error, still_running):
        process = mock.MagicMock()
        process.pid = 4242
        process.poll.return_value = None if still_running else 0
        # Windows에는 killpg와 SIGKILL이 없으므로 없으면 만들어 넣는다.
        with mock.patch.object(process_control.os, "killpg", side_effect=error, create=True) as kill, \
                mock.patch.object(process_control.signal, "SIGKILL", 9, create=True):
            process_control._kill_group(process)
        kill.assert_called_once_with(4242, 9)

    def test_kill_group_ignores_a_group_that_is_already_gone(self):
        self.kill_group_with(ProcessLookupError(), still_running=False)
        self.kill_group_with(ProcessLookupError(), still_running=True)

    def test_kill_group_ignores_permission_error_once_the_child_has_exited(self):
        # macOS는 그룹에 종료된 프로세스만 남으면 EPERM을 낸다. 시간 초과를 가리면 안 된다.
        self.kill_group_with(PermissionError(1, "Operation not permitted"), still_running=False)

    def test_kill_group_raises_permission_error_while_the_child_is_alive(self):
        with self.assertRaises(PermissionError):
            self.kill_group_with(PermissionError(1, "Operation not permitted"), still_running=True)

    def test_drain_after_kill_returns_completed_output(self):
        process = mock.MagicMock()
        process.communicate.return_value = ("done", "")
        original = subprocess.TimeoutExpired("command", 1)
        self.assertEqual(process_control._drain_after_kill(process, original), ("done", ""))
        process.stdout.close.assert_not_called()

    def test_windows_failed_assignment_never_releases_payload(self):
        if sys.platform != "win32":
            return
        kernel = mock.MagicMock()
        kernel.CreateJobObjectW.return_value = 11
        kernel.SetInformationJobObject.return_value = True
        kernel.AssignProcessToJobObject.return_value = False
        child = mock.MagicMock()
        child._handle = 12
        child.poll.return_value = None
        with mock.patch.object(windows_job.ctypes, "WinDLL", return_value=kernel), \
             mock.patch.object(windows_job.subprocess, "Popen", return_value=child):
            with self.assertRaises(OSError):
                windows_job.run(["payload"], cwd=None, stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=4)
        child.communicate.assert_not_called()
        child.kill.assert_called_once()
        child.wait.assert_called_once()

    def test_normal_output_and_return_code(self):
        result = self.run_guarded([sys.executable, "-c", "print('ok')"], cwd=None,
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_requested_python_environment_and_large_output_are_preserved(self):
        result = self.run_guarded([sys.executable, "-c",
                                   "import sys; print(sys.prefix); print('x'*131072); sys.exit(7)"],
                                  cwd=None, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")
        self.assertEqual(result.returncode, 7)
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], sys.prefix)
        self.assertEqual(lines[1], "x" * 131072)

    def test_normal_exit_closes_inherited_output_pipes(self):
        if sys.platform != "win32":
            # POSIX currently cannot drain inherited pipes until its timeout.
            return
        with tempfile.TemporaryDirectory() as tmp:
            ready, late = Path(tmp) / "ready", Path(tmp) / "late"
            # 후손은 제한보다 오래 산다. 호출이 후손의 파이프를 기다리면 제한에 걸려 시험이 실패한다.
            child = ("import sys,time; from pathlib import Path; "
                     "Path(sys.argv[1]).write_text('started'); time.sleep(%d); "
                     "Path(sys.argv[2]).write_text('survived')") % (self.guard + 30)
            parent = ("import subprocess,sys,time; from pathlib import Path; "
                      "subprocess.Popen([sys.executable,'-c',sys.argv[1],sys.argv[2],sys.argv[3]]); "
                      "deadline=time.monotonic()+%d; "
                      "exec('while not Path(sys.argv[2]).exists() and time.monotonic()<deadline:\\n time.sleep(0.05)')"
                      ) % (self.guard // 2)
            result = self.run_guarded([FIXTURE_PYTHON, "-I", "-S", "-B", "-c", parent, child, str(ready), str(late)],
                                      cwd=tmp, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                      encoding="utf-8", errors="replace")
            self.assertEqual(result.returncode, 0)
            self.assertTrue(ready.exists())
            self.assertFalse(late.exists())

    def test_timeout_stops_child_and_grandchild(self):
        with tempfile.TemporaryDirectory() as tmp:
            ready = Path(tmp) / "ready"
            late = Path(tmp) / "late"
            release = Path(tmp) / "release"
            # 고정물은 제한보다 오래 살아야 한다. 먼저 끝나면 시간 초과 없이 정상 종료해 시험이 무의미해진다.
            lifetime = self.expected_timeout + 60
            # 손자는 부모보다 60초 더 산다. 그리고 출력 파이프를 쥐지 않는다. 파이프를 쥐면 종료 신호가 없을 때
            # 호출이 손자가 스스로 끝날 때까지 기다려서, release를 보낼 때는 이미 죽어 있어 생존을 못 잡는다.
            grandchild = ("import sys,time; from pathlib import Path; "
                          "Path(sys.argv[1]).write_text('started'); "
                          "deadline=time.monotonic()+%d; "
                          "exec('while not Path(sys.argv[3]).exists() and time.monotonic()<deadline:\\n time.sleep(0.05)'); "
                          "Path(sys.argv[2]).write_text('survived') if Path(sys.argv[3]).exists() else None") % (lifetime + 60)
            quiet = "stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL"
            child = ("import subprocess,sys,time; "
                     "subprocess.Popen([sys.executable,'-c',sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4]],%s); "
                     "time.sleep(%d)") % (quiet, lifetime)
            parent = ("import subprocess,sys,time; "
                      "subprocess.Popen([sys.executable,'-c',sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4],sys.argv[5]],%s); "
                      "time.sleep(%d)") % (quiet, lifetime)
            command = [FIXTURE_PYTHON, "-I", "-S", "-B", "-c", parent, child, grandchild, str(ready), str(late), str(release)]
            with self.assertRaises(subprocess.TimeoutExpired):
                process_control.run(command, cwd=tmp, stdin=subprocess.DEVNULL, capture_output=True,
                                    text=True, encoding="utf-8", errors="replace", timeout=self.expected_timeout)
            self.assertTrue(ready.exists(), "grandchild must start before the timeout")
            # A survivor must react to a signal sent after timeout, even if it
            # started immediately before the deadline. This avoids a false pass
            # based on a fixed delay measured from its own start.
            release.write_text("release", encoding="utf-8")
            time.sleep(7)
            self.assertFalse(late.exists(), "grandchild survived the process container")

    def test_short_timeout_is_not_delayed_until_descendant_ready(self):
        started = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            process_control.run([FIXTURE_PYTHON, "-I", "-S", "-B", "-c", "import time; time.sleep(120)"],
                                cwd=None, stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=1)
        self.assertLess(time.monotonic() - started, 60, "short timeout must not wait for the payload to finish")

    def test_release_signal_detects_a_surviving_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            ready, release, late = (Path(tmp) / name for name in ("ready", "release", "late"))
            child = ("import sys,time; from pathlib import Path; "
                     "Path(sys.argv[1]).write_text('started'); deadline=time.monotonic()+%d; "
                     "exec('while not Path(sys.argv[2]).exists() and time.monotonic()<deadline:\\n time.sleep(0.05)'); "
                     "Path(sys.argv[3]).write_text('survived') if Path(sys.argv[2]).exists() else None") % (3 * self.guard)
            process = subprocess.Popen([FIXTURE_PYTHON, "-I", "-S", "-B", "-c", child,
                                        str(ready), str(release), str(late)],
                                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + self.guard
                while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue(ready.exists(), "control process must start")
                release.write_text("release", encoding="utf-8")
                process.wait(timeout=self.guard)
                self.assertTrue(late.exists(), "the signal must expose a surviving process")
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)

    def test_normal_exit_stops_background_descendant(self):
        with tempfile.TemporaryDirectory() as tmp:
            ready, release, late = (Path(tmp) / name for name in ("ready", "release", "late"))
            # 후손은 release 신호를 받아야 late를 쓴다. 시작이 늦어져도 "루트가 끝난 뒤에도 살아 있는가"만 가른다.
            child = ("import sys,time; from pathlib import Path; "
                     "Path(sys.argv[1]).write_text('started'); deadline=time.monotonic()+%d; "
                     "exec('while not Path(sys.argv[2]).exists() and time.monotonic()<deadline:\\n time.sleep(0.05)'); "
                     "Path(sys.argv[3]).write_text('survived') if Path(sys.argv[2]).exists() else None") % (3 * self.guard)
            parent = ("import subprocess,sys,time; from pathlib import Path; "
                      "subprocess.Popen([sys.executable,'-c',sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4]],"
                      "stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); "
                      "deadline=time.monotonic()+%d; "
                      "exec('while not Path(sys.argv[2]).exists() and time.monotonic()<deadline:\\n time.sleep(0.05)')"
                      ) % (self.guard // 2)
            result = self.run_guarded([FIXTURE_PYTHON, "-I", "-S", "-B", "-c", parent, child,
                                       str(ready), str(release), str(late)],
                                      cwd=tmp, stdin=subprocess.DEVNULL, capture_output=True,
                                      text=True, encoding="utf-8", errors="replace")
            self.assertEqual(result.returncode, 0)
            self.assertTrue(ready.exists(), "descendant must start before the root exits")
            release.write_text("release", encoding="utf-8")
            time.sleep(7)
            self.assertFalse(late.exists(), "background descendant survived normal exit")

    def test_windows_evaluator_death_stops_job_members(self):
        if sys.platform != "win32":
            # Parent-death monitoring is a Windows-specific contract; POSIX uses process groups.
            return
        with tempfile.TemporaryDirectory() as tmp:
            ready, release, late = (Path(tmp) / name for name in ("ready", "release", "late"))
            child = ("import sys,time; from pathlib import Path; "
                     "Path(sys.argv[1]).write_text('started'); deadline=time.monotonic()+%d; "
                     "exec('while not Path(sys.argv[2]).exists() and time.monotonic()<deadline:\\n time.sleep(0.05)'); "
                     "Path(sys.argv[3]).write_text('survived') if Path(sys.argv[2]).exists() else None") % (3 * self.guard)
            target = ("import subprocess,sys,time; "
                      "subprocess.Popen([sys.executable,'-c',sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4]]); "
                      "time.sleep(%d)") % (2 * self.guard)
            controller = ("import subprocess,sys; sys.path.insert(0,sys.argv[1]); import process_control; "
                          "process_control.run([sys.executable,'-c',sys.argv[2],sys.argv[3],sys.argv[4],sys.argv[5],sys.argv[6]], "
                          "cwd=sys.argv[7],stdin=subprocess.DEVNULL,capture_output=True,text=True,"
                          "encoding='utf-8',errors='replace',timeout=%d)") % (2 * self.guard)
            process = subprocess.Popen([FIXTURE_PYTHON, "-I", "-S", "-B", "-c", controller,
                                        str(Path(__file__).resolve().parent.parent / "scripts"),
                                        target, child, str(ready), str(release), str(late), tmp],
                                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + self.guard
                while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.1)
                self.assertTrue(ready.exists(), "child must start before controller termination")
                process.kill()
                process.wait(timeout=30)
                release.write_text("release", encoding="utf-8")
                time.sleep(7)
                self.assertFalse(late.exists(), "job member survived evaluator termination")
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
