import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugins/myway/skills/code-review/scripts/parity_run.py"
SPEC = importlib.util.spec_from_file_location("code_review_parity_run", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

PY = f'"{sys.executable}" -c'


def program(code: str) -> str:
    """`python -c <code>` 명령 문자열. code 안에는 큰따옴표를 쓰지 않는다."""
    return f'"{sys.executable}" -c "{code}"'


OLD = "import sys;a=sys.argv[1:];n=int(a[1]) if len(a)>1 else -1;print(' '.join(['x']*(n if n>=0 else 3)))"
SAME_AS_OLD = OLD
BROKEN = "import sys;a=sys.argv[1:];n=int(a[1]) if len(a)>1 else -1;print(' '.join(['x']*(3 if n==0 else (n if n>=0 else 3))))"


class RunParity(unittest.TestCase):
    def run_cli(self, ref, target, cases, extra=()):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cases.json"
            path.write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")
            args = ["--cases", str(path), "--ref", ref, "--target", target, "--json", *extra]
            import contextlib, io
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = MODULE.main(args)
            return code, (json.loads(out.getvalue()) if out.getvalue().strip().startswith("{") else None)

    CASES = [
        {"id": "생략", "args": []},
        {"id": "양수", "args": ["--limit", "2"]},
        {"id": "영", "args": ["--limit", "0"]},
    ]

    def test_identical_implementations_pass(self):
        code, report = self.run_cli(program(OLD), program(SAME_AS_OLD), self.CASES)
        self.assertEqual(code, 0)
        self.assertEqual(report["counts"]["같음"], 3)

    def test_broken_port_reports_first_difference(self):
        # 깨뜨린 입력: --limit 0 을 생략과 같게 처리하는 이식본(실제 결함 유형)
        code, report = self.run_cli(program(OLD), program(BROKEN), self.CASES)
        self.assertEqual(code, 1)
        self.assertEqual(report["first_not_same"], "영")
        row = next(r for r in report["cases"] if r["id"] == "영")
        self.assertEqual(row["status"], "다름")
        self.assertEqual(row["differences"][0]["field"], "stdout")

    def test_exit_code_difference_detected(self):
        code, report = self.run_cli(program("import sys;sys.exit(0)"), program("import sys;sys.exit(3)"), [{"id": "a"}])
        self.assertEqual(code, 1)
        self.assertEqual(report["cases"][0]["differences"][0]["field"], "종료 코드")

    def test_stderr_difference_and_ignore_flag(self):
        ref = program("import sys;sys.stderr.write('e1')")
        tgt = program("import sys;sys.stderr.write('e2')")
        self.assertEqual(self.run_cli(ref, tgt, [{"id": "a"}])[0], 1)
        self.assertEqual(self.run_cli(ref, tgt, [{"id": "a"}], ["--ignore-stderr"])[0], 0)

    def test_trailing_whitespace_and_crlf_are_ignored(self):
        ref = program("import sys;sys.stdout.buffer.write(b'a  \\r\\nb\\r\\n')")
        tgt = program("import sys;sys.stdout.buffer.write(b'a\\nb')")
        self.assertEqual(self.run_cli(ref, tgt, [{"id": "a"}])[0], 0)

    def test_stdin_is_passed_to_both(self):
        echo = program("import sys;print(sys.stdin.read().upper())")
        self.assertEqual(self.run_cli(echo, echo, [{"id": "a", "stdin": "abc"}])[0], 0)

    def test_nondeterministic_reference_is_not_compared(self):
        ref = program("import random;print(random.random())")
        code, report = self.run_cli(ref, ref, [{"id": "a"}], ["--repeat", "3"])
        self.assertEqual(code, 1)
        self.assertEqual(report["cases"][0]["status"], "비결정")

    def test_missing_target_command_is_error_not_same(self):
        code, report = self.run_cli(program("print(1)"), "no-such-binary-xyz", [{"id": "a"}])
        self.assertEqual(code, 1)
        self.assertEqual(report["cases"][0]["status"], "실행 오류")
        self.assertEqual(report["cases"][0]["side"], "이식본")

    def test_timeout_is_error(self):
        slow = program("import time;time.sleep(5)")
        code, report = self.run_cli(program("print(1)"), slow, [{"id": "a"}], ["--timeout", "0.5"])
        self.assertEqual(report["cases"][0]["status"], "실행 오류")


class SplitCommand(unittest.TestCase):
    def test_windows_backslash_path_is_kept(self):
        self.assertEqual(MODULE.split_command(r'python old\main.py', windows=True), ["python", r"old\main.py"])
        self.assertEqual(MODULE.split_command(r'"C:\Program Files\py\python.exe" -c "print(1)"', windows=True),
                         [r"C:\Program Files\py\python.exe", "-c", "print(1)"])

    def test_posix_split_keeps_quotes_semantics(self):
        self.assertEqual(MODULE.split_command("node 'a b.js' -x", windows=False), ["node", "a b.js", "-x"])


class RejectsBadInput(unittest.TestCase):
    def write(self, tmp, payload):
        path = Path(tmp) / "cases.json"
        path.write_text(payload, encoding="utf-8")
        return path

    def test_bad_case_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            for payload in ("not json", "[]", "{}", '[{"args": []}]', '[{"id": "a"}, {"id": "a"}]',
                            '[{"id": "a", "args": [1]}]', '[{"id": "a", "env": {"K": 1}}]'):
                with self.assertRaises(ValueError, msg=payload):
                    MODULE.load_cases(self.write(tmp, payload))

    def test_cli_returns_2_on_bad_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "[]")
            self.assertEqual(MODULE.main(["--cases", str(path), "--ref", "x", "--target", "y"]), 2)
            self.assertEqual(MODULE.main(["--cases", str(path), "--ref", "x", "--target", "y", "--repeat", "0"]), 2)


if __name__ == "__main__":
    unittest.main()
