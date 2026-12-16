import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins/myway/skills/visual-design/scripts/check_contrast.py"
SPEC = importlib.util.spec_from_file_location("check_contrast", SCRIPT)
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


class Math(unittest.TestCase):
    def test_known_ratios(self):
        self.assertAlmostEqual(M.ratio((0, 0, 0, 1), (255, 255, 255, 1)), 21.0, places=2)
        self.assertAlmostEqual(M.ratio((255, 255, 255, 1), (255, 255, 255, 1)), 1.0, places=2)
        # #767676 on white is the well-known 4.54:1 boundary
        self.assertAlmostEqual(M.ratio((0x76, 0x76, 0x76, 1), (255, 255, 255, 1)), 4.54, places=2)

    def test_color_forms(self):
        self.assertEqual(M.parse_color("#fff"), (255, 255, 255, 1.0))
        self.assertEqual(M.parse_color("rgb(0, 0, 0)")[:3], (0.0, 0.0, 0.0))
        self.assertAlmostEqual(M.parse_color("hsl(0, 100%, 50%)")[0], 255, places=0)
        with self.assertRaises(ValueError):
            M.parse_color("oklch(0.5 0.1 200)")

    def test_alpha_foreground_is_composited(self):
        low = M.ratio((0, 0, 0, 0.3), (255, 255, 255, 1))
        self.assertLess(low, 21.0)


CSS = """
:root { --fg: #222; --bg: #fff; --muted: #aaa; }
.card { color: var(--fg); background: var(--bg); }
.hint { color: var(--muted); background-color: var(--bg); }
.big  { color: var(--muted); background: var(--bg); font-size: 2rem; }
@media (prefers-color-scheme: dark) { :root { --fg: #eee; --bg: #111; --muted: #444; } }
.grad { color: #fff; background: linear-gradient(#000, #333); }
.unknown { color: oklch(0.5 0.1 200); background: #fff; }
.missing { color: var(--nope); background: #fff; }
.only-color { color: red; }
"""


class Analyze(unittest.TestCase):
    def setUp(self):
        self.r = M.analyze(CSS)
        self.by = {(x["where"]): x for x in self.r["rows"]}

    def test_light_and_dark_are_both_checked(self):
        self.assertEqual(self.r["themes_checked"], ["light", "dark"])
        self.assertEqual(self.by["light .card"]["status"], "통과")
        self.assertEqual(self.by["light .hint"]["status"], "미달")
        self.assertEqual(self.by["dark .hint"]["status"], "미달")

    def test_large_text_uses_3_to_1(self):
        self.assertEqual(self.by["light .big"]["need"], 3.0)
        self.assertEqual(self.by["light .big"]["status"], "미달" if self.by["light .big"]["ratio"] < 3 else "통과")

    def test_uncomputable_is_separate_not_passing(self):
        reasons = {u["where"]: u["reason"] for u in self.r["uncomputable"]}
        self.assertIn("light .grad", reasons)
        self.assertIn("light .unknown", reasons)
        self.assertIn("light .missing", reasons)
        self.assertNotIn("light .grad", self.by)

    def test_single_color_rule_makes_no_pair(self):
        self.assertFalse(any("only-color" in w for w in list(self.by) + [u["where"] for u in self.r["uncomputable"]]))


class Cli(unittest.TestCase):
    def run_css(self, css):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "a.css"
            p.write_text(css, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return M.main([str(p)])

    def test_exit_codes(self):
        self.assertEqual(self.run_css(".a{color:#000;background:#fff}"), 0)
        self.assertEqual(self.run_css(".a{color:#bbb;background:#fff}"), 1)
        self.assertEqual(self.run_css(".a{color:#000;background:linear-gradient(#fff,#eee)}"), 3)
        self.assertEqual(self.run_css(".a{margin:0}"), 2)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(M.main(["nope.css"]), 2)


class Regression(unittest.TestCase):
    """독립 감사 P0-14와 경계값(P0-20)."""

    def test_deep_nesting_exits_2_without_traceback(self):
        css = "@media a{" * 3000 + ".x{color:#000;background:#fff}" + "}" * 3000
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            p = Path(tmp) / "a.css"
            p.write_text(css, encoding="utf-8")
            self.assertEqual(M.main([str(p)]), 2)

    def test_light_rule_overridden_in_dark_is_not_judged_with_light_colors(self):
        css = ".card{color:#777;background:#fff} .dark .card{color:#eee;background:#111}"
        r = M.analyze(css)
        by = {x["where"].split(" ", 1)[0]: x for x in r["rows"]}
        self.assertEqual(by["light"]["status"], "미달")
        dark = [x for x in r["rows"] if x["where"].startswith("dark")]
        self.assertTrue(dark)
        self.assertTrue(all(x["status"] == "통과" for x in dark))
        self.assertFalse(any(x["ratio"] < 4.5 for x in dark))

    def test_boundary_4_5_to_1(self):
        # #777 on #fff = 4.48:1 (미달), #767676 on #fff = 4.54:1 (통과)
        low = M.analyze(".a{color:#777;background:#fff}")["rows"][0]
        ok = M.analyze(".a{color:#767676;background:#fff}")["rows"][0]
        self.assertEqual((low["status"], ok["status"]), ("미달", "통과"))

    def test_large_text_threshold_3_to_1(self):
        # 30px 글자는 큰 글자라 3:1 기준. #949494 on #fff = 3.03:1
        r = M.analyze(".h{color:#949494;background:#fff;font-size:30px}")["rows"][0]
        self.assertEqual((r["need"], r["status"]), (3.0, "통과"))
        small = M.analyze(".h{color:#949494;background:#fff;font-size:14px}")["rows"][0]
        self.assertEqual(small["status"], "미달")


if __name__ == "__main__":
    unittest.main()
