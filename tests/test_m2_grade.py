import ast
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import m2_grade  # noqa: E402

SENTINEL = "SENTINEL_HIDDEN_NAME"
MESSAGE = "SENTINEL_ASSERT_MESSAGE"
GOOD = "def add(a, b):\n    return a + b\n\ndef mul(a, b):\n    return a * b\n"
BAD_ADD = "def add(a, b):\n    return a - b\n\ndef mul(a, b):\n    return a * b\n"

HIDDEN_TEST = f'''import unittest
from solution import add, mul


class TestHidden(unittest.TestCase):
    def test_{SENTINEL}_f2p(self):
        self.assertEqual(add(1, 2), 3, "{MESSAGE}")

    def test_p2p_mul(self):
        self.assertEqual(mul(2, 3), 6, "{MESSAGE}")
'''
F2P = f"hidden_tests.test_h.TestHidden.test_{SENTINEL}_f2p"
P2P = "hidden_tests.test_h.TestHidden.test_p2p_mul"


def make_case(root, manifest=None, tests=True):
    case = Path(root) / "dummy-case"
    case.mkdir()
    if manifest is None:
        manifest = {"fail_to_pass": [F2P], "pass_to_pass": [P2P]}
    (case / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    if tests:
        (case / "tests").mkdir()
        (case / "tests" / "test_h.py").write_text(HIDDEN_TEST, encoding="utf-8")
    return case


def make_bundle(root, files, name="bundle.zip"):
    path = Path(root) / name
    with zipfile.ZipFile(path, "w") as archive:
        for member, text in files.items():
            archive.writestr(member, text)
    return path


class GradeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def run_cli(self, bundle, case, *extra):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "m2_grade.py"), "--bundle", str(bundle), "--case-dir", str(case),
             "--case-id", "dummy-case", "--arm", "skill", "--repeat", "1", *extra],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)

    def test_all_hidden_tests_passing_is_pass_with_counts(self):
        case = make_case(self.root)
        self.assertEqual(m2_grade.grade(make_bundle(self.root, {"solution.py": GOOD}), case), ("PASS", 1, 1))

    def test_failing_fail_to_pass_is_fail_with_partial_counts(self):
        case = make_case(self.root)
        self.assertEqual(m2_grade.grade(make_bundle(self.root, {"solution.py": BAD_ADD}), case), ("FAIL", 0, 1))

    def test_import_error_and_process_kill_are_fail_not_error(self):
        case = make_case(self.root)
        broken = make_bundle(self.root, {"solution.py": "raise RuntimeError('boom')\n"}, "a.zip")
        self.assertEqual(m2_grade.grade(broken, case), ("FAIL", 0, 0))
        killer = make_bundle(self.root, {"solution.py": "import os\nos._exit(1)\n"}, "b.zip")
        self.assertEqual(m2_grade.grade(killer, case), ("FAIL", 0, 0))

    def test_infinite_loop_is_timeout(self):
        case = make_case(self.root)
        looping = make_bundle(self.root, {"solution.py": "while True:\n    pass\n"})
        self.assertEqual(m2_grade.grade(looping, case, timeout=2), ("TIMEOUT", 0, 0))

    def test_unusable_inputs_are_error(self):
        case = make_case(self.root)
        corrupt = Path(self.root) / "corrupt.zip"
        corrupt.write_bytes(b"not a zip")
        self.assertEqual(m2_grade.grade(corrupt, case), ("ERROR", 0, 0))
        good = make_bundle(self.root, {"solution.py": GOOD}, "good.zip")
        missing = Path(self.root) / "missing"
        missing.mkdir()
        self.assertEqual(m2_grade.grade(good, missing), ("ERROR", 0, 0))
        duplicated = make_case(self.root / "missing", {"fail_to_pass": [F2P, F2P], "pass_to_pass": [P2P]})
        self.assertEqual(m2_grade.grade(good, duplicated), ("ERROR", 0, 0))
        no_tests = Path(self.root) / "other"
        no_tests.mkdir()
        self.assertEqual(m2_grade.grade(good, make_case(no_tests, tests=False)), ("ERROR", 0, 0))

    def test_unsafe_bundle_members_are_rejected_without_writing_outside(self):
        case = make_case(self.root)
        escape = make_bundle(self.root, {"solution.py": GOOD, "../escaped.py": "x = 1\n"}, "escape.zip")
        self.assertEqual(m2_grade.grade(escape, case), ("ERROR", 0, 0))
        self.assertFalse((self.root.parent / "escaped.py").exists())
        absolute = make_bundle(self.root, {"solution.py": GOOD, "/abs.py": "x = 1\n"}, "abs.zip")
        self.assertEqual(m2_grade.grade(absolute, case), ("ERROR", 0, 0))
        # Windows의 zipfile은 읽을 때 역슬래시를 슬래시로 바꾸므로 ".."가 드러나 거부되고, 그 밖의 OS는 역슬래시 자체를 거부한다.
        backslash = make_bundle(self.root, {"solution.py": GOOD, "sub\\..\\..\\escaped2.py": "x = 1\n"}, "bs.zip")
        self.assertEqual(m2_grade.grade(backslash, case), ("ERROR", 0, 0))
        self.assertFalse((self.root.parent / "escaped2.py").exists())
        link = Path(self.root) / "link.zip"
        with zipfile.ZipFile(link, "w") as archive:
            info = zipfile.ZipInfo("solution.py")
            info.create_system = 3
            info.external_attr = 0o120777 << 16
            archive.writestr(info, "/etc/passwd")
        self.assertEqual(m2_grade.grade(link, case), ("ERROR", 0, 0))

    def test_planted_hidden_tests_package_is_replaced(self):
        case = make_case(self.root)
        planted = {"solution.py": BAD_ADD,
                   "hidden_tests/test_h.py": "import unittest\nclass TestHidden(unittest.TestCase):\n"
                                             f"    def test_{SENTINEL}_f2p(self):\n        pass\n"
                                             "    def test_p2p_mul(self):\n        pass\n"}
        self.assertEqual(m2_grade.grade(make_bundle(self.root, planted), case), ("FAIL", 0, 1))

    def test_oversized_bundle_is_error(self):
        case = make_case(self.root)
        original = m2_grade.MAX_TOTAL_BYTES
        m2_grade.MAX_TOTAL_BYTES = 50
        try:
            big = make_bundle(self.root, {"solution.py": GOOD + "# " + "x" * 200 + "\n"})
            self.assertEqual(m2_grade.grade(big, case), ("ERROR", 0, 0))
        finally:
            m2_grade.MAX_TOTAL_BYTES = original


class MinimalVerdictTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "m2_grade.py"), *args],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)

    def test_failing_run_exposes_nothing_but_the_five_fields(self):
        case = make_case(self.root)
        bundle = make_bundle(self.root, {"solution.py": BAD_ADD})
        out = self.root / "verdict.json"
        result = self.cli("--bundle", str(bundle), "--case-dir", str(case), "--case-id", "dummy-case",
                          "--arm", "none", "--repeat", "2", "--out", str(out))
        self.assertEqual(result.returncode, 0)
        verdict = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(set(verdict), set(m2_grade.VERDICT_KEYS))
        self.assertEqual(verdict, {"case_id": "dummy-case", "arm": "none", "repeat": 2,
                                   "f2p_passed": 0, "p2p_passed": 1, "status": "FAIL"})
        for text in (result.stdout, result.stderr, out.read_text(encoding="utf-8")):
            self.assertNotIn(SENTINEL, text)
            self.assertNotIn(MESSAGE, text)
            self.assertNotIn("Traceback", text)
            self.assertNotIn("AssertionError", text)

    def test_error_paths_print_nothing_from_tests_or_exceptions(self):
        case = make_case(self.root)
        corrupt = self.root / "corrupt.zip"
        corrupt.write_bytes(b"not a zip")
        result = self.cli("--bundle", str(corrupt), "--case-dir", str(case), "--case-id", "dummy-case",
                          "--arm", "skill", "--repeat", "1")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["status"], "ERROR")
        self.assertEqual(result.stderr, "")
        self.assertNotIn("zip", result.stdout.lower().replace('"status"', ""))
        # 산출물이 시험 중 표준 출력·오류에 내용을 써도 판정 출력에 섞이지 않는다.
        noisy = make_bundle(self.root, {"solution.py": "import sys\nprint('LEAK_STDOUT')\nprint('LEAK_STDERR', file=sys.stderr)\n" + GOOD}, "noisy.zip")
        result = self.cli("--bundle", str(noisy), "--case-dir", str(case), "--case-id", "dummy-case",
                          "--arm", "skill", "--repeat", "1")
        self.assertNotIn("LEAK", result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "PASS")

    def test_usage_errors_exit_two_without_echoing_inputs(self):
        for args in ([], ["--bundle", "x"], ["--bundle", "x", "--case-dir", "y", "--case-id", "SECRET Bad", "--arm", "skill", "--repeat", "1"],
                     ["--bundle", "x", "--case-dir", "y", "--case-id", "dummy-case", "--arm", "other", "--repeat", "1"],
                     ["--bundle", "x", "--case-dir", "y", "--case-id", "dummy-case", "--arm", "skill", "--repeat", "0"],
                     ["--bundle", "x", "--case-dir", "y", "--case-id", "dummy-case", "--arm", "skill", "--repeat", "1", "--timeout", "0"]):
            result = self.cli(*args)
            self.assertEqual(result.returncode, 2, args)
            self.assertNotIn("SECRET", result.stdout + result.stderr)
            self.assertEqual(result.stdout, "")

    def test_output_file_is_never_overwritten(self):
        case = make_case(self.root)
        bundle = make_bundle(self.root, {"solution.py": GOOD})
        out = self.root / "verdict.json"
        out.write_text("keep", encoding="utf-8")
        result = self.cli("--bundle", str(bundle), "--case-dir", str(case), "--case-id", "dummy-case",
                          "--arm", "skill", "--repeat", "1", "--out", str(out))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(out.read_text(encoding="utf-8"), "keep")

    def test_validate_verdict_rejects_extra_free_text_and_bad_types(self):
        good = {"case_id": "dummy-case", "arm": "skill", "repeat": 1, "f2p_passed": 1, "p2p_passed": 1, "status": "PASS"}
        self.assertEqual(m2_grade.validate_verdict(dict(good)), good)
        bad = [dict(good, test_name="x"), dict(good, total=2), {k: v for k, v in good.items() if k != "status"},
               dict(good, repeat=True), dict(good, repeat=0), dict(good, repeat=21), dict(good, f2p_passed=-1),
               dict(good, p2p_passed=1.0), dict(good, status="SKIPPED"), dict(good, arm="concise"),
               dict(good, case_id="Bad Id"), dict(good, case_id="a" * 65), [], "text"]
        for value in bad:
            with self.assertRaises(ValueError, msg=value):
                m2_grade.validate_verdict(value)

    def test_case_id_with_trailing_newline_is_rejected(self):
        good = {"case_id": "dummy-case", "arm": "skill", "repeat": 1, "f2p_passed": 1, "p2p_passed": 1, "status": "PASS"}
        for case_id in ("dummy-case\n", "dummy-case\r\n", "\ndummy-case"):
            with self.assertRaises(ValueError, msg=repr(case_id)):
                m2_grade.validate_verdict(dict(good, case_id=case_id))


class StandaloneTests(unittest.TestCase):
    # 허용 목록은 3.9에서도 있는 표준 라이브러리 모듈뿐이다(sys.stdlib_module_names는 3.10부터라 쓰지 않는다).
    ALLOWED_IMPORTS = {"json", "os", "re", "shutil", "signal", "subprocess", "sys", "tempfile", "zipfile", "pathlib"}

    def test_grader_imports_only_allowed_standard_library_modules(self):
        tree = ast.parse((ROOT / "scripts" / "m2_grade.py").read_text(encoding="utf-8"))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module.split(".")[0])
        self.assertTrue(names)
        self.assertEqual(names - self.ALLOWED_IMPORTS, set())

    def test_grader_parses_as_python_39(self):
        source = (ROOT / "scripts" / "m2_grade.py").read_text(encoding="utf-8")
        ast.parse(source, feature_version=(3, 9))


if __name__ == "__main__":
    unittest.main()
