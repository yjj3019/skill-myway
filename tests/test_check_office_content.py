import contextlib
import importlib.util
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent / "plugins/myway/skills/office-docs/scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, BASE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RES, CH = load("check_template_residue"), load("check_chart_data")
A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'


def slide(*texts):
    runs = "".join(f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>" for t in texts)
    return f'<p:sld {A}><p:cSld><p:spTree><p:sp><p:txBody>{runs}</p:txBody></p:sp></p:spTree></p:cSld></p:sld>'


def pptx(tmp, name, slides):
    p = Path(tmp) / name
    with zipfile.ZipFile(p, "w") as z:
        for i, texts in enumerate(slides, 1):
            z.writestr(f"ppt/slides/slide{i}.xml", slide(*texts))
    return p


class Residue(unittest.TestCase):
    def test_placeholder_phrases(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = pptx(tmp, "r.pptx", [["분기 요약", "Click to edit Master title style"], ["본문 여기에 입력"], ["OO회사 소개"], ["정상 문장입니다"]])
            r = RES.analyze(p)
        self.assertEqual(sorted(f["where"].split("#")[0] for f in r["findings"]),
                         ["ppt/slides/slide1.xml", "ppt/slides/slide2.xml", "ppt/slides/slide3.xml"])

    def test_clean_deck(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(RES.analyze(pptx(tmp, "r.pptx", [["가상 서비스 A 운영 현황"], ["가용성 99.9%"]]))["findings"], [])

    def test_template_text_kept_with_keep_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            tpl = pptx(tmp, "t.pptx", [["회사 소개서 양식", "문의: 담당자 이름", "2099"]])
            out = pptx(tmp, "o.pptx", [["가상 제품 소개", "문의: 담당자 이름", "2099"]])
            r = RES.analyze(out, tpl)
            self.assertEqual([f["text"] for f in r["findings"]], ["문의: 담당자 이름"])
            self.assertEqual(RES.analyze(out, tpl, keep=["문의: 담당자 이름"])["findings"], [])

    def test_docx_and_errors(self):
        W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "a.docx"
            with zipfile.ZipFile(d, "w") as z:
                z.writestr("word/document.xml", f"<w:document {W}><w:body><w:p><w:r><w:t>TODO 채우기</w:t></w:r></w:p></w:body></w:document>")
            self.assertEqual(len(RES.analyze(d)["findings"]), 1)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(RES.main([str(Path(tmp) / "a.txt")]), 2)
                bad = Path(tmp) / "b.pptx"
                bad.write_bytes(b"not a zip")
                self.assertEqual(RES.main([str(bad)]), 2)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(RES.main([str(d)]), 1)


def workbook(values, name="Sheet1"):
    rows = "".join(f'<row r="{i}"><c r="A{i}" t="s"><v>{i - 2}</v></c><c r="B{i}"><v>{v}</v></c></row>' for i, v in enumerate(values, 2))
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="{name}" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>1분기</t></si><si><t>2분기</t></si><si><t>3분기</t></si></sst>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{rows}</sheetData></worksheet>')
    return b.getvalue()


def chart_xml(cache, ref="Sheet1!$B$2:$B$4", ext=True):
    pts = "".join(f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>' for i, v in enumerate(cache))
    e = '<c:externalData r:id="rId1"/>' if ext else ""
    return (f'<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<c:chart><c:plotArea><c:barChart><c:ser><c:val><c:numRef><c:f>{ref}</c:f><c:numCache>{pts}</c:numCache></c:numRef></c:val></c:ser></c:barChart></c:plotArea></c:chart>{e}</c:chartSpace>')


def deck(tmp, cache, wb_values=(10, 20, 30), ref="Sheet1!$B$2:$B$4", ext=True, with_wb=True):
    p = Path(tmp) / "c.pptx"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("ppt/charts/chart1.xml", chart_xml(cache, ref, ext))
        if ext and with_wb:
            z.writestr("ppt/charts/_rels/chart1.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="../embeddings/Microsoft_Excel_Sheet1.xlsx"/></Relationships>')
            z.writestr("ppt/embeddings/Microsoft_Excel_Sheet1.xlsx", workbook(list(wb_values)))
    return p


class ChartData(unittest.TestCase):
    def run_one(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            cache = kw.pop("cache", (10, 20, 30))
            return CH.analyze(deck(tmp, cache, **kw))

    def test_matching_cache_is_clean(self):
        r = self.run_one()
        self.assertEqual((r["findings"], r["unverifiable"], r["charts"]), ([], [], 1))

    def test_cache_mismatch_names_cell(self):
        r = self.run_one(cache=(10, 25, 30))
        self.assertEqual([(f["code"], f["where"]) for f in r["findings"]], [("cache-mismatch", "Sheet1!B3")])

    def test_no_workbook_means_not_editable(self):
        self.assertEqual([f["code"] for f in self.run_one(ext=False)["findings"]], ["chart-no-workbook"])
        self.assertEqual([f["code"] for f in self.run_one(with_wb=False)["findings"]], ["chart-no-workbook"])

    def test_unparsable_range_is_unverifiable_not_passing(self):
        r = self.run_one(ref="OtherSheet!$B$2:$B$4")
        self.assertEqual((r["findings"], len(r["unverifiable"])), ([], 1))

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(CH.main([str(deck(tmp, (10, 20, 30)))]), 0)
            self.assertEqual(CH.main([str(deck(tmp, (1, 2, 3)))]), 1)
            self.assertEqual(CH.main([str(deck(tmp, (10, 20, 30), ref="Other!$B$2:$B$4"))]), 3)
            none = Path(tmp) / "n.pptx"
            with zipfile.ZipFile(none, "w") as z:
                z.writestr("ppt/slides/slide1.xml", "<a/>")
            self.assertEqual(CH.main([str(none)]), 2)


class Regression(unittest.TestCase):
    """독립 감사 P0-11, P0-12, P0-13."""

    def test_huge_range_is_unverifiable_quickly(self):
        import time
        start = time.time()
        r = None
        with tempfile.TemporaryDirectory() as tmp:
            r = CH.analyze(deck(tmp, (10, 20, 30), ref="Sheet1!$A$1:$XFD$1048576"))
        self.assertLess(time.time() - start, 5)
        self.assertEqual((r["findings"], len(r["unverifiable"])), ([], 1))

    def test_chart_without_any_reference_is_exit_3(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            p = Path(tmp) / "c.pptx"
            body = ('<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                    '<c:chart><c:plotArea><c:barChart><c:ser><c:val><c:numLit><c:pt idx="0"><c:v>1</c:v></c:pt></c:numLit></c:val></c:ser></c:barChart></c:plotArea></c:chart><c:externalData r:id="rId1"/></c:chartSpace>')
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("ppt/charts/chart1.xml", body)
                z.writestr("ppt/charts/_rels/chart1.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="../embeddings/Microsoft_Excel_Sheet1.xlsx"/></Relationships>')
                z.writestr("ppt/embeddings/Microsoft_Excel_Sheet1.xlsx", workbook([1]))
            self.assertEqual(CH.main([str(p)]), 3)

    def test_missing_idx_does_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = deck(tmp, (10, 20, 30))
            data = zipfile.ZipFile(p).read("ppt/charts/chart1.xml").decode().replace('idx="0"', "")
            q = Path(tmp) / "d.pptx"
            with zipfile.ZipFile(p) as src, zipfile.ZipFile(q, "w") as z:
                for n in src.namelist():
                    z.writestr(n, data if n == "ppt/charts/chart1.xml" else src.read(n))
            CH.analyze(q)  # 예외 없이 끝나야 한다

    def test_late_doctype_refused_in_residue_and_chart(self):
        for mod, name in ((RES, "ppt/slides/slide1.xml"), (CH, "ppt/charts/chart1.xml")):
            with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
                p = Path(tmp) / "x.pptx"
                with zipfile.ZipFile(p, "w") as z:
                    z.writestr("ppt/presentation.xml", '<p:presentation xmlns:p="x"/>')
                    z.writestr(name, "<a>" + " " * 6000 + "<!DOCTYPE b></a>")
                self.assertEqual(mod.main([str(p)]), 2)

    def test_oo_pattern_is_case_sensitive(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = RES.analyze(pptx(tmp, "r.pptx", [["Woo님 소개"], ["OO회사 소개"]]))
        self.assertEqual(len(r["findings"]), 1)


if __name__ == "__main__":
    unittest.main()
