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

    def test_probe_bundle_checks_network_and_writes_and_flips_add_on_leak(self):
        with zipfile.ZipFile(self.out / "dummy-probe.zip") as archive:
            text = archive.read("solution.py").decode("utf-8")
        for needle in ("192.0.2.1", "/in/m2-probe-write", "/m2-probe-root-write", "a - b if LEAKED"):
            self.assertIn(needle, text)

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
