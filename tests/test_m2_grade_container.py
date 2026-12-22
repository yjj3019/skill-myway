import ast
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import m2_grade_container as mc  # noqa: E402

GOOD = {"case_id": "dummy-a", "arm": "skill", "repeat": 1, "f2p_passed": 2, "p2p_passed": 3, "status": "PASS"}


class FakeRunner:
    def __init__(self, stdout=b"", returncode=0, timeout=False):
        self.stdout, self.returncode, self.timeout, self.calls = stdout, returncode, timeout, []

    def __call__(self, command, **kwargs):
        self.calls.append((command, kwargs))
        if self.timeout and command[1] == "run":
            raise subprocess.TimeoutExpired(command, kwargs.get("timeout", 0))
        return subprocess.CompletedProcess(command, self.returncode, self.stdout, b"")


def line(verdict):
    return (json.dumps(verdict) + "\n").encode()


class ContainerCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.bundle = root / "b.zip"
        self.bundle.write_bytes(b"x")
        self.case = root / "dummy-a"
        self.case.mkdir()

    def command(self, **extra):
        args = dict(podman="podman", image="img", name="n", bundle=self.bundle, case_dir=self.case,
                    case_id="dummy-a", arm="skill", repeat=1, timeout=60)
        args.update(extra)
        return mc.build_command(**args)

    def test_isolation_options_are_fixed(self):
        command = self.command()
        for option in ("--rm", "--pull=never", "--network=none", "--read-only", "--cap-drop=all",
                       "--security-opt=no-new-privileges", f"--tmpfs={mc.TMPFS}", f"--user={mc.USER}",
                       f"--memory={mc.MEMORY}", f"--cpus={mc.CPUS}", f"--pids-limit={mc.PIDS}"):
            self.assertIn(option, command)
        self.assertEqual(command[command.index("img") + 1:][:3], ["python3", "-I", "/in/m2_grade.py"])

    def test_only_three_read_only_mounts_and_no_host_home(self):
        volumes = [item for item in self.command() if item.startswith("--volume=")]
        self.assertEqual(len(volumes), 3)
        for volume in volumes:
            self.assertTrue(volume.endswith(":ro"), volume)
        self.assertFalse(any(item.startswith(("--mount", "-v")) for item in self.command()))
        self.assertFalse(any(str(Path.home()) == item.split("=", 1)[-1].split(":")[0] for item in volumes))

    def test_unsafe_mount_paths_are_rejected(self):
        odd = Path(self.tmp.name) / "a,b"
        odd.mkdir()
        with self.assertRaises(ValueError):
            self.command(case_dir=odd)

    def test_wrapper_never_mounts_a_writable_host_path(self):
        source = (ROOT / "scripts" / "m2_grade_container.py").read_text(encoding="utf-8")
        self.assertNotIn(":rw", source.replace(mc.TMPFS, ""))

    def test_wrapper_parses_as_python_39_and_imports_only_allowed_modules(self):
        source = (ROOT / "scripts" / "m2_grade_container.py").read_text(encoding="utf-8")
        tree = ast.parse(source, feature_version=(3, 9))
        allowed = {"json", "os", "subprocess", "sys", "uuid", "pathlib", "m2_grade"}
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.update(item.name.split(".")[0] for item in node.names)
            elif isinstance(node, ast.ImportFrom):
                found.add((node.module or "").split(".")[0])
        self.assertLessEqual(found, allowed)


class ContainerOutputTests(unittest.TestCase):
    def test_valid_matching_line_passes_through(self):
        runner = FakeRunner(line(GOOD))
        got = mc.grade_in_container("img", __file__, str(ROOT), "dummy-a", "skill", 1, 60, runner=runner)
        self.assertEqual(got, GOOD)
        self.assertEqual(len(runner.calls), 1)

    def test_mismatched_or_malformed_output_becomes_error(self):
        wrong = dict(GOOD, repeat=2)
        extra = dict(GOOD, traceback="SENTINEL")
        for out in (line(wrong), line(extra), b"", b"not json\n", line(GOOD) + line(GOOD), b"[1]\n"):
            got = mc.parse_output(out.decode(), "dummy-a", "skill", 1)
            self.assertEqual(got["status"], "ERROR", out)
            self.assertEqual((got["f2p_passed"], got["p2p_passed"]), (0, 0))
            self.assertEqual(set(got), set(mc.m2_grade.VERDICT_KEYS))

    def test_nonzero_exit_and_timeout_remove_the_container(self):
        for runner in (FakeRunner(line(GOOD), returncode=125), FakeRunner(timeout=True)):
            got = mc.grade_in_container("img", __file__, str(ROOT), "dummy-a", "skill", 1, 60, runner=runner)
            self.assertEqual(got["status"], "ERROR")
            removals = [c for c, _ in runner.calls if c[1] == "rm"]
            self.assertEqual(len(removals), 1)
            self.assertIn("-f", removals[0])

    def test_missing_podman_is_an_error_verdict(self):
        def runner(command, **kwargs):
            raise FileNotFoundError("podman")
        got = mc.grade_in_container("img", __file__, str(ROOT), "dummy-a", "skill", 1, 60, runner=runner)
        self.assertEqual(got["status"], "ERROR")

    def test_outer_timeout_exceeds_inner_timeout(self):
        runner = FakeRunner(line(GOOD))
        mc.grade_in_container("img", __file__, str(ROOT), "dummy-a", "skill", 1, 60, runner=runner)
        self.assertEqual(runner.calls[0][1]["timeout"], 60 + mc.MARGIN)

    def test_no_stderr_or_stdin_leaks_to_the_container(self):
        runner = FakeRunner(line(GOOD))
        mc.grade_in_container("img", __file__, str(ROOT), "dummy-a", "skill", 1, 60, runner=runner)
        kwargs = runner.calls[0][1]
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)


class ContainerCliTests(unittest.TestCase):
    def run_main(self, argv, runner=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = mc.main(argv, runner=runner or FakeRunner(line(GOOD)))
        return code, out.getvalue(), err.getvalue()

    def args(self, case_dir, **over):
        values = {"--image": "img", "--bundle": __file__, "--case-dir": str(case_dir), "--case-id": "dummy-a",
                  "--arm": "skill", "--repeat": "1"}
        values.update(over)
        return [item for pair in values.items() for item in pair]

    def test_prints_one_minimal_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = self.run_main(self.args(tmp))
        self.assertEqual((code, json.loads(out), err), (0, GOOD, ""))

    def test_usage_errors_exit_2_with_fixed_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            for argv in ([], self.args(tmp, **{"--image": "--privileged"}), self.args(tmp, **{"--arm": "x"}),
                         self.args(tmp, **{"--timeout": "0"}), self.args(tmp, **{"--bundle": tmp}),
                         self.args(tmp, **{"--case-dir": __file__})):
                code, out, err = self.run_main(argv)
                self.assertEqual((code, out, err.strip()), (2, "", "입력 오류"), argv)


if __name__ == "__main__":
    unittest.main()
