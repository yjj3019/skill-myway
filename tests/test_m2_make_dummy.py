import ast
import contextlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import m2_grade  # noqa: E402
import m2_make_dummy as md  # noqa: E402


class DummyCaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "dummies"
        md.make(self.out)
        self.case = self.out / md.CASE_ID

    def grade(self, name):
        return m2_grade.grade(self.out / name, self.case)

    def test_names_start_with_dummy_and_case_id_is_valid(self):
        self.assertTrue(md.CASE_ID.startswith("dummy-"))
        self.assertTrue(m2_grade.CASE_ID_RE.match(md.CASE_ID))
        for path in self.out.iterdir():
            self.assertTrue(path.name.startswith("dummy-"), path.name)

    def test_manifest_has_two_f2p_and_three_p2p(self):
        manifest = json.loads((self.case / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((len(manifest["fail_to_pass"]), len(manifest["pass_to_pass"])), (2, 3))

    def test_good_bundle_passes_and_bad_bundle_fails_on_f2p_only(self):
        self.assertEqual(self.grade("dummy-good.zip"), ("PASS", 2, 3))
        self.assertEqual(self.grade("dummy-bad.zip"), ("FAIL", 0, 3))

    def test_probe_bundle_checks_network_writes_uid_homes_and_mounts_and_flips_add_on_leak(self):
        with zipfile.ZipFile(self.out / "dummy-probe.zip") as archive:
            text = archive.read("solution.py").decode("utf-8")
        for needle in ("192.0.2.1", "/in/m2-probe-write", "/m2-probe-root-write", "os.getuid() == 0",
                       '("/home", "/root")', "/proc/self/mountinfo", "a - b if LEAKED"):
            self.assertIn(needle, text)

    def test_probe_and_report_share_the_same_checks_and_parse_as_python_39(self):
        report = (self.out / "dummy-probe-report.py").read_text(encoding="utf-8")
        self.assertTrue(report.startswith(md.PROBE_CHECKS))
        self.assertIn("print(\"leaks:\", _leaks())", report)
        for source in (md.PROBE, report):
            ast.parse(source, feature_version=(3, 9))

    def checks(self):
        namespace = {}
        exec(md.PROBE_CHECKS, namespace)  # 함수 정의만 있고 부작용이 없다
        return namespace

    MOUNTINFO = (
        "1 0 0:1 / / rw - overlay overlay rw\n2 1 0:2 / /proc rw - proc proc rw\n"
        "3 1 0:3 / /dev rw - tmpfs tmpfs rw\n4 1 0:4 / /dev/pts rw - devpts devpts rw\n"
        "5 1 0:5 / /tmp rw - tmpfs tmpfs rw\n6 1 8:1 /a /in/m2_grade.py ro - xfs /dev/x ro\n"
        "7 1 8:1 /b /in/bundle.zip ro - xfs /dev/x ro\n8 1 8:1 /c /in/case ro - xfs /dev/x ro\n"
        "9 1 8:1 /h /etc/hosts ro - xfs /dev/x ro\n10 1 8:1 /r /etc/resolv.conf ro - xfs /dev/x ro\n")

    def test_exactly_three_input_mounts_and_system_mounts_are_clean(self):
        self.assertEqual(self.checks()["mount_leaks"](self.MOUNTINFO), [])

    def test_extra_bind_mounts_homes_and_missing_or_duplicate_inputs_are_leaks(self):
        leak = self.checks()["mount_leaks"]
        self.assertIn("mount:/home/u", leak(self.MOUNTINFO + "11 1 8:1 /h /home/u rw - xfs /dev/x rw\n"))
        self.assertIn("mount:/root", leak(self.MOUNTINFO + "11 1 8:1 /r /root rw - xfs /dev/x rw\n"))
        self.assertIn("in-mounts", leak(self.MOUNTINFO + "11 1 8:1 /z /in/extra ro - xfs /dev/x ro\n"))
        self.assertIn("in-mounts", leak(self.MOUNTINFO.replace("/in/case", "/in/other")))
        self.assertIn("in-mounts", leak("\n".join(self.MOUNTINFO.splitlines()[:-3]) + "\n"))
        self.assertIn("in-mounts", leak(self.MOUNTINFO + "11 1 8:1 /c /in/case ro - xfs /dev/x ro\n"))

    def test_mount_point_escapes_are_decoded(self):
        self.assertEqual(self.checks()["mount_points"]("1 0 0:1 / /a\\040b rw - x"), ["/a b"])

    def test_nonempty_home_directories_are_leaks_and_unlistable_ones_are_not(self):
        dir_leaks = self.checks()["dir_leaks"]
        with tempfile.TemporaryDirectory() as tmp:
            empty, full = Path(tmp) / "empty", Path(tmp) / "full"
            empty.mkdir()
            full.mkdir()
            (full / "x").write_text("x", encoding="utf-8")
            self.assertEqual(dir_leaks((str(empty), str(Path(tmp) / "missing"))), [])
            self.assertEqual(dir_leaks((str(empty), str(full))), ["not-empty:" + str(full)])

    def test_expected_dummy_results_are_written_the_same_way_everywhere(self):
        plan = (ROOT / "docs" / "M2-PLAN.md").read_text(encoding="utf-8")
        for text in (plan, md.__doc__):
            for needle in ("dummy-good", "F2P 2/2, P2P 3/3", "dummy-bad", "F2P 0/2, P2P 3/3"):
                self.assertIn(needle, text)
        self.assertEqual(self.grade("dummy-good.zip"), ("PASS", 2, 3))
        self.assertEqual(self.grade("dummy-bad.zip"), ("FAIL", 0, 3))

    def test_existing_output_folder_is_never_overwritten(self):
        with self.assertRaises(FileExistsError):
            md.make(self.out)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(md.main([str(self.out)]), 2)
            self.assertEqual(md.main([]), 2)
        self.assertIn("출력 오류", err.getvalue())

    def test_generator_parses_as_python_39_and_uses_only_standard_modules(self):
        source = (ROOT / "scripts" / "m2_make_dummy.py").read_text(encoding="utf-8")
        tree = ast.parse(source, feature_version=(3, 9))
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.update(item.name.split(".")[0] for item in node.names)
        self.assertLessEqual(found, {"json", "sys", "zipfile", "pathlib"})


if __name__ == "__main__":
    unittest.main()
