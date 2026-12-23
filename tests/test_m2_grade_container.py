import ast
import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import m2_grade_container as mc  # noqa: E402

DIGEST = "registry.invalid/py@sha256:" + "a" * 64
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
        (self.case / "tests").mkdir(parents=True)
        (self.case / "manifest.json").write_text("{}", encoding="utf-8")
        (self.case / "tests" / "test_h.py").write_text("x = 1\n", encoding="utf-8")

    def command(self, **extra):
        args = dict(podman="podman", image=DIGEST, name="n", grader=ROOT / "scripts" / "m2_grade.py",
                    bundle=self.bundle, case_dir=self.case, case_id="dummy-a", arm="skill", repeat=1, timeout=60)
        args.update(extra)
        return mc.build_command(**args)

    def test_isolation_options_are_fixed(self):
        command = self.command()
        for option in ("--rm", "--pull=never", "--network=none", "--read-only", "--read-only-tmpfs=false",
                       "--cap-drop=all",
                       "--security-opt=no-new-privileges", f"--tmpfs={mc.TMPFS}", f"--user={mc.USER}", "--passwd=false",
                       f"--memory={mc.MEMORY}", f"--cpus={mc.CPUS}", f"--pids-limit={mc.PIDS}"):
            self.assertIn(option, command)
        # 쓰기 가능한 곳은 /tmp와 /dev/shm 두 tmpfs뿐이다(/dev/shm은 multiprocessing의 잠금·큐용)
        self.assertEqual([item for item in command if item.startswith("--tmpfs")],
                         [f"--tmpfs={mc.TMPFS}", "--tmpfs=/dev/shm:rw,size=64m,mode=1777"])
        self.assertEqual(command[command.index(DIGEST) + 1:][:3], ["python3", "-I", "/in/m2_grade.py"])

    def test_every_mount_is_read_only_and_relabelled_with_z(self):
        volumes = [item for item in self.command() if item.startswith("--volume=")]
        self.assertEqual(len(volumes), 3)
        for volume in volumes:
            self.assertTrue(volume.endswith(":ro,Z"), volume)
        self.assertEqual([v.split(":/in/")[1] for v in volumes],
                         ["m2_grade.py:ro,Z", "bundle.zip:ro,Z", "case:ro,Z"])
        self.assertFalse(any(item.startswith(("--mount", "-v")) for item in self.command()))

    def test_selinux_separation_is_never_disabled(self):
        source = (ROOT / "scripts" / "m2_grade_container.py").read_text(encoding="utf-8")
        self.assertNotIn("label=disable", source.replace("`label=disable`", ""))
        self.assertNotIn("label=disable", " ".join(self.command()))
        self.assertFalse(any(item.startswith("--security-opt=label") for item in self.command()))
        self.assertNotIn("--privileged", self.command())

    def test_mounts_are_staged_copies_not_the_originals(self):
        with tempfile.TemporaryDirectory() as staging:
            grader, bundle, case = mc.stage_inputs(staging, self.bundle, self.case)
            for copy, original in ((bundle, self.bundle), (case, self.case)):
                self.assertNotEqual(copy.resolve(), original.resolve())
                self.assertTrue(str(copy.resolve()).startswith(str(Path(staging).resolve())))
            self.assertEqual(grader.read_bytes(), (ROOT / "scripts" / "m2_grade.py").read_bytes())
            self.assertEqual(bundle.read_bytes(), b"x")
            self.assertEqual((case / "tests" / "test_h.py").read_text(encoding="utf-8"), "x = 1\n")
            command = self.command(grader=grader, bundle=bundle, case_dir=case)
            joined = " ".join(command)
            self.assertNotIn(str(self.case.resolve()), joined)
            self.assertNotIn(str(self.bundle.resolve()), joined)

    def test_staged_copies_are_world_readable(self):
        with tempfile.TemporaryDirectory() as staging:
            grader, bundle, case = mc.stage_inputs(staging, self.bundle, self.case)
            if os.name != "posix":  # POSIX 권한 비트는 Windows에서 의미가 없어 파일 존재만 본다
                self.assertTrue(grader.is_file() and bundle.is_file() and case.is_dir())
                return
            self.assertEqual(stat.S_IMODE(grader.stat().st_mode), 0o644)
            self.assertEqual(stat.S_IMODE(bundle.stat().st_mode), 0o644)
            self.assertEqual(stat.S_IMODE(case.stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE((case / "tests").stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE((case / "manifest.json").stat().st_mode), 0o644)

    def test_staging_rejects_symlinks_and_odd_entries(self):
        link = self.case / "tests" / "link.py"
        try:
            link.symlink_to(self.bundle)
        except (OSError, NotImplementedError):
            link = None
        with tempfile.TemporaryDirectory() as staging:
            if link is not None:
                with self.assertRaises(ValueError):
                    mc.stage_inputs(staging, self.bundle, self.case)
        with tempfile.TemporaryDirectory() as staging:
            with self.assertRaises(ValueError):
                mc.stage_inputs(staging, self.case / "missing.zip", self.case)

    def test_staging_folder_is_removed_after_grading(self):
        seen = []

        def runner(command, **kwargs):
            seen.append([c for c in command if c.startswith("--volume=")][0].split(":/in/")[0][len("--volume="):])
            return subprocess.CompletedProcess(command, 0, line(GOOD), b"")

        mc.grade_in_container(DIGEST, self.bundle, self.case, "dummy-a", "skill", 1, 60, runner=runner)
        self.assertTrue(seen)
        self.assertFalse(Path(seen[0]).exists())
        self.assertFalse(Path(seen[0]).parent.exists())

    def test_image_must_be_a_sha256_digest(self):
        good = ["registry.invalid/py@sha256:" + "0" * 64, "py@sha256:" + "f" * 64,
                "registry.invalid:5000/team/py@sha256:" + "1" * 64]
        for image in good:
            self.assertEqual(mc.check_image(image), image)
        bad = ["img", "registry.invalid/py:3.11", "registry.invalid/py:latest", "py@sha256:" + "a" * 63,
               "py@sha256:" + "A" * 64, "py@sha256:" + "a" * 65, "py@sha512:" + "a" * 64, "@sha256:" + "a" * 64,
               "--privileged", "-v@sha256:" + "a" * 64, "", " py@sha256:" + "a" * 64, "py @sha256:" + "a" * 64,
               "py@sha256:" + "a" * 64 + "\n--privileged", "py@sha256:" + "a" * 64 + "\n",
               "py@sha256:" + "a" * 64 + "\r\n", None, 5]
        for image in bad:
            with self.assertRaises(ValueError, msg=repr(image)):
                mc.check_image(image)
            with self.assertRaises(ValueError, msg=repr(image)):
                self.command(image=image)

    def test_unsafe_mount_paths_are_rejected(self):
        odd = Path(self.tmp.name) / "a,b"
        odd.mkdir()
        with self.assertRaises(ValueError):
            self.command(case_dir=odd)

    def test_wrapper_has_no_writable_host_mount(self):
        source = (ROOT / "scripts" / "m2_grade_container.py").read_text(encoding="utf-8")
        # 쓰기 가능한 것은 호스트 경로가 아닌 tmpfs 두 개뿐이다
        self.assertNotIn(":rw", source.replace(mc.TMPFS, "").replace(mc.SHM_TMPFS, ""))

    def test_wrapper_parses_as_python_39_and_imports_only_allowed_modules(self):
        source = (ROOT / "scripts" / "m2_grade_container.py").read_text(encoding="utf-8")
        tree = ast.parse(source, feature_version=(3, 9))
        allowed = {"json", "os", "re", "shutil", "subprocess", "sys", "tempfile", "uuid", "pathlib", "m2_grade"}
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.update(item.name.split(".")[0] for item in node.names)
            elif isinstance(node, ast.ImportFrom):
                found.add((node.module or "").split(".")[0])
        self.assertLessEqual(found, allowed)


class ContainerOutputTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bundle = Path(tmp.name) / "b.zip"
        self.bundle.write_bytes(b"x")
        self.case = Path(tmp.name) / "dummy-a"
        self.case.mkdir()
        (self.case / "manifest.json").write_text("{}", encoding="utf-8")

    def grade(self, runner, **extra):
        args = dict(image=DIGEST, bundle=self.bundle, case_dir=self.case, case_id="dummy-a", arm="skill",
                    repeat=1, timeout=60, runner=runner)
        args.update(extra)
        return mc.grade_in_container(**args)

    def test_valid_matching_line_passes_through(self):
        runner = FakeRunner(line(GOOD))
        got = self.grade(runner)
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
            got = self.grade(runner)
            self.assertEqual(got["status"], "ERROR")
            removals = [c for c, _ in runner.calls if c[1] == "rm"]
            self.assertEqual(len(removals), 1)
            self.assertIn("-f", removals[0])

    def test_missing_podman_is_an_error_verdict(self):
        def runner(command, **kwargs):
            raise FileNotFoundError("podman")
        got = self.grade(runner)
        self.assertEqual(got["status"], "ERROR")

    def test_outer_timeout_exceeds_inner_timeout(self):
        runner = FakeRunner(line(GOOD))
        self.grade(runner)
        self.assertEqual(runner.calls[0][1]["timeout"], 60 + mc.MARGIN)

    def test_no_stderr_or_stdin_leaks_to_the_container(self):
        runner = FakeRunner(line(GOOD))
        self.grade(runner)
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
        values = {"--image": DIGEST, "--bundle": __file__, "--case-dir": str(case_dir), "--case-id": "dummy-a",
                  "--arm": "skill", "--repeat": "1"}
        values.update(over)
        return [item for pair in values.items() for item in pair]

    def test_prints_one_minimal_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = self.run_main(self.args(tmp))
        self.assertEqual((code, json.loads(out), err), (0, GOOD, ""))

    def test_usage_errors_exit_2_with_fixed_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            for argv in ([], self.args(tmp, **{"--image": "--privileged"}), self.args(tmp, **{"--image": "img"}),
                         self.args(tmp, **{"--image": "registry.invalid/py:3.11"}), self.args(tmp, **{"--arm": "x"}),
                         self.args(tmp, **{"--timeout": "0"}), self.args(tmp, **{"--bundle": tmp}),
                         self.args(tmp, **{"--case-dir": __file__})):
                code, out, err = self.run_main(argv)
                self.assertEqual((code, out, err.strip()), (2, "", "입력 오류"), argv)


if __name__ == "__main__":
    unittest.main()
