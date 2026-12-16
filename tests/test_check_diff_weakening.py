import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins/myway/skills/code-review/scripts/check_diff_weakening.py"
SPEC = importlib.util.spec_from_file_location("check_diff_weakening", SCRIPT)
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


def diff(path, hunk, status=""):
    return f"diff --git a/{path} b/{path}\n{status}--- a/{path}\n+++ b/{path}\n{hunk}"


def signals(text):
    return [(s["signal"], s["location"]) for s in M.analyze(M.parse_diff(text))]


class Detect(unittest.TestCase):
    def test_deleted_test_file(self):
        t = "diff --git a/tests/test_a.py b/tests/test_a.py\ndeleted file mode 100644\n--- a/tests/test_a.py\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-def test_x():\n-    assert 1\n"
        self.assertEqual(signals(t), [("test-deleted", "tests/test_a.py")])

    def test_counts_down(self):
        t = diff("tests/test_a.py", "@@ -1,4 +1,2 @@\n-def test_x():\n-    assert a == 1\n-def test_y():\n-    assert b == 2\n+def test_x():\n+    pass\n")
        names = {s for s, _ in signals(t)}
        self.assertIn("test-count-down", names)
        self.assertIn("assert-count-down", names)

    def test_skip_and_silencer(self):
        t = diff("tests/test_a.py", "@@ -1,1 +1,3 @@\n+" + "@" + "pytest.mark.skip\n+x = f()  # noqa\n+y = g()  # noqa: E501 -- 긴 URL\n")
        got = signals(t)
        self.assertIn(("skip-added", "tests/test_a.py:1"), got)
        self.assertIn(("silencer-no-reason", "tests/test_a.py:2"), got)
        self.assertNotIn(("silencer-no-reason", "tests/test_a.py:3"), got)

    def test_stub_body_in_source(self):
        t = diff("src/a.py", "@@ -3,1 +3,2 @@\n+    raise NotImplementedError\n+    pass\n")
        self.assertEqual([s for s, _ in signals(t)], ["stub-body", "stub-body"])

    def test_policy_file(self):
        self.assertEqual(signals(diff("CLAUDE.md", "@@ -1,1 +1,1 @@\n-a\n+b\n"))[0][0], "policy-file")

    def test_threshold_direction(self):
        loosen = diff("docs/x.md", "@@ -1,1 +1,1 @@\n-커버리지 최소 90% 이상\n+커버리지 최소 70% 이상\n")
        tighten = diff("docs/x.md", "@@ -1,1 +1,1 @@\n-커버리지 최소 70% 이상\n+커버리지 최소 90% 이상\n")
        self.assertEqual([s for s, _ in signals(loosen)], ["threshold-loosened"])
        self.assertEqual(signals(tighten), [])
        maxloose = diff("docs/x.md", "@@ -1,1 +1,1 @@\n-타임아웃 최대 30초\n+타임아웃 최대 90초\n")
        self.assertEqual([s for s, _ in signals(maxloose)], ["threshold-loosened"])

    def test_clean_diff(self):
        t = diff("src/a.py", "@@ -1,1 +1,2 @@\n-x = 1\n+x = 2\n+y = 3\n")
        self.assertEqual(signals(t), [])
        t2 = diff("tests/test_a.py", "@@ -1,1 +1,3 @@\n+def test_new():\n+    assert f() == 1\n+    assert g() == 2\n")
        self.assertEqual(signals(t2), [])

    def test_body_lines_that_look_like_headers_are_not_headers(self):
        t = diff("tests/test_a.py", "@@ -1,3 +1,0 @@\n--- 주석처럼 보이는 줄\n-def test_x():\n-    assert 1\n")
        self.assertIn("test-count-down", {s for s, _ in signals(t)})
        t2 = diff("src/a.py", "@@ -1,1 +1,2 @@\n+++i\n+x\n")
        self.assertEqual(len(M.parse_diff(t2)), 1)

    def test_output_never_contains_line_text(self):
        t = diff("src/a.py", "@@ -1,1 +1,1 @@\n+    raise NotImplementedError  # SECRET-TOKEN-123\n")
        self.assertNotIn("SECRET-TOKEN-123", str(signals(t)) + str(M.analyze(M.parse_diff(t))))


class Cli(unittest.TestCase):
    def run_cli(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "d.patch"
            p.write_text(text, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return M.main(["--diff", str(p)])

    def test_exit_codes(self):
        self.assertEqual(self.run_cli(diff("src/a.py", "@@ -1,1 +1,1 @@\n-a\n+b\n")), 0)
        self.assertEqual(self.run_cli(diff("src/a.py", "@@ -1,1 +1,1 @@\n+    pass\n")), 1)
        self.assertEqual(self.run_cli("not a diff"), 2)

    def test_missing_file_is_not_ran(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(M.main(["--diff", "nope.patch"]), 2)


if __name__ == "__main__":
    unittest.main()


class Regression(unittest.TestCase):
    """독립 감사가 재현한 구멍의 회귀 시험."""

    def test_rename_out_of_tests_is_caught(self):
        t = ("diff --git a/tests/test_a.py b/src/a.py\nsimilarity index 40%\nrename from tests/test_a.py\nrename to src/a.py\n"
             "--- a/tests/test_a.py\n+++ b/src/a.py\n@@ -1,4 +1,1 @@\n-def test_x():\n-    assert 1\n-def test_y():\n-    assert 2\n+x = 1\n")
        self.assertIn("test-moved-out", {s for s, _ in signals(t)})

    def test_pure_rename_inside_tests_is_not_flagged(self):
        t = "diff --git a/tests/test_a.py b/tests/test_b.py\nsimilarity index 100%\nrename from tests/test_a.py\nrename to tests/test_b.py\n"
        self.assertEqual(signals(t), [])

    def test_false_success_patterns(self):
        for added in ("run_checks || true", "continue-on-error: true", "    assert True", "self.assertTrue(True)"):
            t = diff("scripts/x.sh", f"@@ -1,1 +1,1 @@\n-run\n+{added}\n")
            self.assertIn("false-success", {s for s, _ in signals(t)}, added)

    def test_exit_code_forced_to_zero(self):
        t = diff("scripts/check.py", "@@ -9,1 +9,1 @@\n-    return 1\n+    return 0\n")
        self.assertIn("false-success", {s for s, _ in signals(t)})
        ok = diff("scripts/check.py", "@@ -9,1 +9,1 @@\n-    x = compute()\n+    return 0\n")
        self.assertNotIn("false-success", {s for s, _ in signals(ok)})

    def test_broad_except_added(self):
        for added in ("    except:", "    except Exception:", "    except Exception as exc:"):
            t = diff("src/a.py", f"@@ -3,1 +3,1 @@\n+{added}\n")
            self.assertIn("broad-except", {s for s, _ in signals(t)}, added)
        t = diff("src/a.py", "@@ -3,1 +3,1 @@\n+    except ValueError:\n")
        self.assertNotIn("broad-except", {s for s, _ in signals(t)})
