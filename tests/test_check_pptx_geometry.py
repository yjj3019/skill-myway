import contextlib
import importlib.util
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins/myway/skills/office-docs/scripts/check_pptx_geometry.py"
SPEC = importlib.util.spec_from_file_location("check_pptx_geometry", SCRIPT)
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)

W, H = 9144000, 5143500  # 16:9
NS = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'


def sp(name, x, y, w, h, text="", sz=1800, with_xfrm=True):
    xfrm = f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>' if with_xfrm else ""
    body = f'<p:txBody><a:bodyPr/><a:p><a:r><a:rPr sz="{sz}"/><a:t>{text}</a:t></a:r></a:p></p:txBody>' if text else ""
    return f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="{name}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>{xfrm}</p:spPr>{body}</p:sp>'


def pic(name, x, y, w, h):
    return (f'<p:pic><p:nvPicPr><p:cNvPr id="3" name="{name}"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr><p:blipFill/>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm></p:spPr></p:pic>')


def make(tmp, slides):
    path = Path(tmp) / "t.pptx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("ppt/presentation.xml", f'<p:presentation {NS}><p:sldSz cx="{W}" cy="{H}"/></p:presentation>')
        for i, shapes in enumerate(slides, 1):
            z.writestr(f"ppt/slides/slide{i}.xml", f'<p:sld {NS}><p:cSld><p:spTree>{"".join(shapes)}</p:spTree></p:cSld></p:sld>')
    return path


def codes(slides, **kw):
    with tempfile.TemporaryDirectory() as tmp:
        r = M.analyze(make(tmp, slides), **kw)
    return [(f["slide"], f["code"]) for f in r["findings"]], r


class Detect(unittest.TestCase):
    def test_clean_slide(self):
        got, r = codes([[sp("제목", 500000, 300000, 8000000, 800000, "분기 실적 요약")]])
        self.assertEqual(got, [])
        self.assertEqual(r["slides"], 1)

    def test_out_of_bounds(self):
        self.assertEqual(codes([[sp("밖", 8500000, 300000, 2000000, 800000, "x")]])[0], [(1, "out-of-bounds")])
        self.assertEqual(codes([[sp("음수", -10, 0, 100000, 100000, "x")]])[0][0], (1, "out-of-bounds"))

    def test_overlap_only_between_text_shapes(self):
        a = sp("A", 500000, 500000, 3000000, 1000000, "가나다")
        b = sp("B", 1000000, 700000, 3000000, 1000000, "라마바")
        self.assertIn((1, "overlap"), codes([[a, b]])[0])
        deco = sp("장식", 1000000, 700000, 3000000, 1000000)
        self.assertNotIn((1, "overlap"), codes([[a, deco]])[0])

    def test_small_text_and_threshold_parameter(self):
        s = sp("작음", 500000, 300000, 8000000, 800000, "작은 글자", sz=800)
        self.assertIn((1, "small-text"), codes([[s]])[0])
        self.assertNotIn((1, "small-text"), codes([[s]], min_pt=8)[0])

    def test_korean_overflow_estimate(self):
        long = "가" * 200
        self.assertIn((1, "overflow-estimate"), codes([[sp("긴글", 500000, 300000, 3000000, 500000, long)]])[0])
        self.assertNotIn((1, "overflow-estimate"), codes([[sp("짧은글", 500000, 300000, 8000000, 800000, "가나다")]])[0])

    def test_full_image_slide(self):
        self.assertIn((1, "full-image-slide"), codes([[pic("전면", 0, 0, W, H)]])[0])
        self.assertNotIn((1, "full-image-slide"), codes([[pic("작은그림", 0, 0, 2000000, 1000000)]])[0])

    def test_inherited_position_is_counted_not_passed(self):
        got, r = codes([[sp("상속", 0, 0, 0, 0, "텍스트", with_xfrm=False)]])
        self.assertEqual(got, [])
        self.assertEqual(r["position_inherited"], 1)

    def test_findings_carry_slide_numbers(self):
        got, _ = codes([[sp("정상", 500000, 300000, 8000000, 800000, "ok")], [sp("밖", 8500000, 0, 2000000, 500000, "x")]])
        self.assertEqual(got, [(2, "out-of-bounds")])


class Cli(unittest.TestCase):
    def test_exit_codes_and_bad_input(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            ok = make(tmp, [[sp("제목", 500000, 300000, 8000000, 800000, "ok")]])
            self.assertEqual(M.main([str(ok)]), 0)
            bad = make(tmp, [[sp("밖", 9000000, 0, 2000000, 500000, "x")]])
            self.assertEqual(M.main([str(bad)]), 1)
            junk = Path(tmp) / "junk.pptx"
            junk.write_bytes(b"not a zip")
            self.assertEqual(M.main([str(junk)]), 2)
            self.assertEqual(M.main([str(Path(tmp) / "none.pptx")]), 2)

    def test_dtd_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.pptx"
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("ppt/presentation.xml", '<!DOCTYPE a [<!ENTITY b "c">]><p:presentation xmlns:p="x"/>')
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(M.main([str(p)]), 2)


class Regression(unittest.TestCase):
    """독립 감사 P0-10, P0-12."""

    def test_inherited_only_deck_is_exit_3_not_0(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            p = make(tmp, [[sp("상속", 0, 0, 0, 0, "텍스트", with_xfrm=False)]])
            self.assertEqual(M.main([str(p)]), 3)

    def test_small_text_is_found_even_without_position(self):
        got, _ = codes([[sp("상속작은글", 0, 0, 0, 0, "작은 글자", sz=600, with_xfrm=False)]])
        self.assertIn((1, "small-text"), got)

    def test_findings_are_capped(self):
        shapes = [sp(f"밖{i}", 9000000, 0, 2000000, 100000, "x") for i in range(500)]
        with tempfile.TemporaryDirectory() as tmp:
            r = M.analyze(make(tmp, [shapes]))
        self.assertEqual(len(r["findings"]), M.MAX_FINDINGS)
        self.assertTrue(r["findings_truncated"])
        self.assertGreater(r["findings_total"], M.MAX_FINDINGS)

    def test_doctype_after_first_4kb_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.pptx"
            pad = " " * 6000
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("ppt/presentation.xml", f'<p:presentation xmlns:p="x">{pad}<!DOCTYPE a></p:presentation>')
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(M.main([str(p)]), 2)


if __name__ == "__main__":
    unittest.main()
