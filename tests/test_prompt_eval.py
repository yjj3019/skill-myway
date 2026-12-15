import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugins/myway/skills/prompt-engineering/scripts/prompt_eval.py"
SPEC = importlib.util.spec_from_file_location("pe_prompt_eval", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


_TMP = tempfile.TemporaryDirectory()
FAKE = Path(_TMP.name) / "fake_model.py"
FAKE.write_text("import sys\nt = sys.stdin.read()\nprint('{\"label\": \"bug\"}' if 'crash' in t else '```json\\n{\"label\": \"other\"}\\n```')\n", encoding="utf-8")
FLAKY = Path(_TMP.name) / "flaky_model.py"
FLAKY.write_text("import sys, pathlib\nf = pathlib.Path(sys.argv[1])\nn = int(f.read_text() or 0) if f.exists() else 0\nf.write_text(str(n + 1))\nsys.stdin.read()\nprint('ok' if n % 2 == 0 else 'no')\n", encoding="utf-8")
COUNTER = Path(_TMP.name) / "counter.txt"


def runner(script: Path, *args: str) -> str:
    return " ".join([f'"{sys.executable}"', f'"{script}"', *[f'"{a}"' for a in args]])


ECHO_JSON = runner(FAKE)


class Check(unittest.TestCase):
    def test_each_expect_kind_passes_and_fails(self):
        self.assertEqual(MODULE.check('{"a": 1}', {"json_equals": {"a": 1}}), [])
        self.assertEqual(MODULE.check('{"a": 2}', {"json_equals": {"a": 1}}), ["json_equals"])
        self.assertEqual(MODULE.check('{"a": 1, "b": 2}', {"json_keys": ["a"]}), ["json_keys"])
        self.assertEqual(MODULE.check("```json\n{}\n```", {"json_equals": {}}), ["json_parse"])
        self.assertEqual(MODULE.check("ok", {"regex": "^ok$", "contains": ["o"], "not_contains": ["x"]}), [])
        self.assertEqual(MODULE.check("ok", {"not_regex": "ok"}), ["not_regex"])
        self.assertEqual(MODULE.check("abcdef", {"max_chars": 3}), ["max_chars"])

    def test_placeholder_and_append(self):
        self.assertEqual(MODULE.build_prompt("A {{INPUT}} B", "x"), "A x B")
        self.assertEqual(MODULE.build_prompt("A\n", "x"), "A\n\nx")


class Evaluate(unittest.TestCase):
    def run_cli(self, cases, command, extra=()):
        import contextlib, io
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "p.txt").write_text("분류해: {{INPUT}}", encoding="utf-8")
            (Path(tmp) / "c.json").write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = MODULE.main(["--prompt", str(Path(tmp) / "p.txt"), "--cases", str(Path(tmp) / "c.json"),
                                    "--runner", command, "--repeat", "2", "--json", *extra])
            return code, json.loads(out.getvalue()) if out.getvalue().strip().startswith("{") else None

    def test_good_and_bad_cases_are_separated(self):
        cases = [{"id": "crash", "input": "crash on start", "expect": {"json_equals": {"label": "bug"}}},
                 {"id": "fenced", "input": "hello", "expect": {"json_equals": {"label": "other"}}}]
        code, report = self.run_cli(cases, ECHO_JSON)
        self.assertEqual(code, 1)
        by = {r["id"]: r for r in report["cases"]}
        self.assertEqual(by["crash"]["passed"], 2)
        self.assertEqual(by["fenced"]["passed"], 0)  # 코드펜스가 붙어 JSON 전체 일치가 아님
        self.assertEqual(report["pass_rate"], 0.5)

    def test_all_pass_returns_zero(self):
        cases = [{"id": "crash", "input": "crash", "expect": {"contains": ["bug"]}}]
        self.assertEqual(self.run_cli(cases, ECHO_JSON)[0], 0)

    def test_unstable_case_detected(self):
        COUNTER.write_text("0")
        cases = [{"id": "c", "input": "x", "expect": {"regex": "^ok$"}}]
        code, report = self.run_cli(cases, runner(FLAKY, str(COUNTER)))
        self.assertEqual(code, 1)
        self.assertTrue(report["cases"][0]["unstable"])
        self.assertEqual(report["cases"][0]["passed"], 1)

    def test_runner_failure_is_error_not_pass(self):
        code, report = self.run_cli([{"id": "c", "input": "x", "expect": {"contains": [""]}}], "no-such-binary-xyz")
        self.assertEqual(code, 1)
        self.assertEqual(report["cases"][0]["errors"], 2)
        self.assertEqual(report["cases"][0]["passed"], 0)


class RejectsBadCases(unittest.TestCase):
    def test_invalid_case_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.json"
            for payload in ("nope", "[]", '[{"id": "a", "input": "x"}]', '[{"id": "a", "input": "x", "expect": {}}]',
                            '[{"id": "a", "input": "x", "expect": {"bogus": 1}}]',
                            '[{"id": "a", "input": "x", "expect": {"regex": "("}}]',
                            '[{"id": "a", "input": "x", "expect": {"contains": "s"}}]',
                            '[{"id": "a", "input": "x", "expect": {"contains": ["s"]}}, {"id": "a", "input": "y", "expect": {"contains": ["s"]}}]'):
                path.write_text(payload, encoding="utf-8")
                with self.assertRaises(ValueError, msg=payload):
                    MODULE.load_cases(path)

    def test_cli_input_errors_return_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "p.txt"
            empty.write_text("", encoding="utf-8")
            cases = Path(tmp) / "c.json"
            cases.write_text("[]", encoding="utf-8")
            self.assertEqual(MODULE.main(["--prompt", str(empty), "--cases", str(cases), "--runner", "x"]), 2)


if __name__ == "__main__":
    unittest.main()
