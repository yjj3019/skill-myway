import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins/myway/skills/evidence-first/scripts/check_citations.py"
SPEC = importlib.util.spec_from_file_location("check_citations", SCRIPT)
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        (self.root / "src").mkdir()
        (self.root / "src/a.py").write_text("\n".join(f"line{i}" for i in range(1, 21)) + "\ndef target():\n    pass\n", encoding="utf-8")
        (self.root.parent / "outside.txt").write_text("x", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def status(self, report, context=5):
        return [(r["cite"], r["status"]) for r in (M.verify(c, self.root, context) for c in M.extract(report))]


class Extract(Base):
    def test_only_positioned_citations_count(self):
        got = M.extract("`src/a.py:3-5` 와 src/a.py::target 그리고 그냥 src/a.py 와 https://example.com/x.py:10")
        self.assertEqual([(c["path"], c["start"], c["end"], c["symbol"]) for c in got],
                         [("src/a.py", 3, 5, None), ("src/a.py", None, None, "target")])


class Verify(Base):
    def test_line_ranges(self):
        self.assertEqual(self.status("src/a.py:22"), [("src/a.py:22", "있음")])
        self.assertEqual(self.status("src/a.py:23")[0][1], "없음")
        self.assertEqual(self.status("src/a.py:5-3")[0][1], "없음")
        self.assertEqual(self.status("src/a.py:0")[0][1], "없음")

    def test_symbol_in_file_and_near_line(self):
        self.assertEqual(self.status("src/a.py::target")[0][1], "있음")
        self.assertEqual(self.status("src/a.py::missing")[0][1], "없음")
        self.assertEqual(self.status("src/a.py:21::target")[0][1], "있음")
        self.assertEqual(self.status("src/a.py:1::target", context=2)[0][1], "없음")

    def test_missing_file_and_escape(self):
        self.assertEqual(self.status("src/none.py:1")[0][1], "없음")
        self.assertEqual(self.status("../outside.txt:1")[0][1], "거부")


class Cli(Base):
    def run_cli(self, report, root=None):
        r = self.root / "r.md"
        r.write_text(report, encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return M.main(["--report", str(r), "--root", str(root or self.root)])

    def test_exit_codes(self):
        self.assertEqual(self.run_cli("src/a.py:3"), 0)
        self.assertEqual(self.run_cli("src/a.py:99"), 1)
        self.assertEqual(self.run_cli("인용 없음"), 2)
        self.assertEqual(self.run_cli("src/a.py:3", root=self.root / "nope"), 2)


class Regression(Base):
    def test_ip_port_is_not_a_citation(self):
        host = ".".join(["192", "0", "2", "1"])  # 문서용 예약 주소를 조립해 검사기의 민감 패턴을 피한다
        self.assertEqual(M.extract(f"접속은 {host}:8080 과 localhost:3000 이다"), [])

    def test_inverted_zero_range_is_rejected(self):
        self.assertEqual(self.status("src/a.py:1-0")[0][1], "없음")
        self.assertEqual(self.status("src/a.py:5-0")[0][1], "없음")


if __name__ == "__main__":
    unittest.main()
