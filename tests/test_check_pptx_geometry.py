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


class Boundaries(unittest.TestCase):
    """변이 시험에서 살아남은 경계 비교를 고정한다(경계 위는 통과, 1 EMU 넘으면 발견)."""

    def oob(self, x, y, w, h):
        return (1, "out-of-bounds") in codes([[sp("경계", x, y, w, h)]])[0]

    def test_shape_touching_the_slide_edges_is_inside(self):
        self.assertFalse(self.oob(0, 0, W, H))

    def test_one_emu_over_each_edge_is_out_of_bounds(self):
        self.assertTrue(self.oob(0, 0, W + 1, H))
        self.assertTrue(self.oob(0, 0, W, H + 1))
        self.assertTrue(self.oob(-1, 0, W, H))
        self.assertTrue(self.oob(0, -1, W, H))
        self.assertFalse(self.oob(1, 1, W - 1, H - 1))

    def test_full_image_threshold_is_ninety_percent_inclusive(self):
        exact = codes([[pic("정확히90", 0, 0, W, int(0.9 * H))]])[0]
        below = codes([[pic("조금작음", 0, 0, W, int(0.9 * H) - 1)]])[0]
        self.assertIn((1, "full-image-slide"), exact)
        self.assertNotIn((1, "full-image-slide"), below)

    def test_findings_cap_is_exclusive_at_the_limit(self):
        def total(n):
            shapes = [sp(f"밖{i}", W + 10, 0, 100, 100) for i in range(n)]
            with tempfile.TemporaryDirectory() as tmp:
                return M.analyze(make(tmp, [shapes]))
        at = total(M.MAX_FINDINGS)
        over = total(M.MAX_FINDINGS + 1)
        self.assertFalse(at["findings_truncated"])
        self.assertEqual(len(at["findings"]), M.MAX_FINDINGS)
        self.assertTrue(over["findings_truncated"])
        self.assertEqual(over["findings_total"], M.MAX_FINDINGS + 1)

    def test_text_stats_cjk_ranges_and_spaces(self):
        def stats(t):
            el = M.ET.fromstring(f'<p:sp {NS}><p:txBody><a:p><a:r><a:t>{t}</a:t></a:r></a:p></p:txBody></p:sp>')
            paras, _ = M.text_stats(el)
            return paras[0][:2] if paras else (0, 0)
        for ch in ("\uac00", "\ud7a3", "\u3040", "\u30ff", "\u4e00", "\u9fff"):
            self.assertEqual(stats(ch), (1, 0), hex(ord(ch)))
        for ch in ("\uabff", "\ud7a4", "\u303f", "\u3100", "\u4dff", "\ua000"):
            self.assertEqual(stats(ch), (0, 1), hex(ord(ch)))
        self.assertEqual(stats("a b"), (0, 2))  # 공백은 세지 않는다


class MoreBoundaries(unittest.TestCase):
    """2차 변이 시험에서 남은 생존 변이를 고정한다."""

    def test_graphic_frame_position_is_read_from_p_xfrm(self):
        frame = ('<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="5" name="표프레임"/></p:nvGraphicFramePr>'
                 f'<p:xfrm><a:off x="{W}" y="0"/><a:ext cx="1000" cy="1000"/></p:xfrm></p:graphicFrame>')
        got, r = codes([[frame]])
        self.assertIn((1, "out-of-bounds"), got)
        self.assertEqual(r["findings"][0]["shape"], "표프레임")

    def test_finding_names_the_shape_and_falls_back_to_the_tag(self):
        got, r = codes([[sp("이름있음", W, 0, 1000, 1000)]])
        self.assertEqual(r["findings"][0]["shape"], "이름있음")
        bare = ('<p:cxnSp><p:spPr><a:xfrm><a:off x="%d" y="0"/><a:ext cx="1000" cy="1000"/></a:xfrm></p:spPr></p:cxnSp>' % W)
        self.assertEqual(codes([[bare]])[1]["findings"][0]["shape"], "cxnSp")

    def test_inherited_position_small_text_threshold_is_exclusive(self):
        at = codes([[sp("경계글자", 0, 0, 0, 0, "글자", sz=1000, with_xfrm=False)]])[0]
        below = codes([[sp("경계글자", 0, 0, 0, 0, "글자", sz=999, with_xfrm=False)]])[0]
        self.assertNotIn((1, "small-text"), at)
        self.assertIn((1, "small-text"), below)

    def test_overlap_threshold_is_twenty_percent_of_the_smaller_shape(self):
        def overlap(offset):
            a = sp("A", 0, 0, 1000000, 1000000, "가")
            b = sp("B", offset, 0, 1000000, 1000000, "나")
            return (1, "overlap") in codes([[a, b]])[0]
        self.assertFalse(overlap(800001))   # 겹침 19.9999%
        self.assertTrue(overlap(799999))    # 겹침 20.0001%

    def test_either_doctype_or_entity_alone_is_refused(self):
        for marker in ("<!DOCTYPE a>", "<!ENTITY a 'b'>"):
            with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
                p = Path(tmp) / "x.pptx"
                with zipfile.ZipFile(p, "w") as z:
                    z.writestr("ppt/presentation.xml", f'<p:presentation {NS}><p:sldSz cx="{W}" cy="{H}"/></p:presentation>')
                    z.writestr("ppt/slides/slide1.xml", f'<p:sld {NS}>{marker}<p:cSld><p:spTree/></p:cSld></p:sld>')
                self.assertEqual(M.main([str(p)]), 2, marker)


if __name__ == "__main__":
    unittest.main()
