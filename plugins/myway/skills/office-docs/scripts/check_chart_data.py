#!/usr/bin/env python3
"""PPTX·DOCX의 차트가 편집 가능한지(내장 통합문서가 있고 차트 캐시와 값이 맞는지) 구조에서 확인한다. 표준 라이브러리만 쓴다.

사용: python check_chart_data.py 파일.pptx [--json]

검사:
  chart-no-workbook   차트에 내장 통합문서(embeddings/*.xlsx) 연결이 없음 → 데이터 편집이 안 됨
  cache-mismatch      차트 캐시의 숫자가 내장 통합문서의 같은 범위 값과 다름
  cache-unverifiable  수식 범위나 통합문서 셀을 읽지 못해 대조하지 못함(통과로 세지 않고 따로 센다)
읽는 것은 차트의 `c:val`·`c:cat`의 `c:f`(예 Sheet1!$B$2:$B$5)와 `c:numCache`, 통합문서 시트 XML의 숫자 셀뿐이다. 문자열 캐시는
공유 문자열을 풀어 비교한다. 렌더 결과를 대신하지 않는다.
종료 코드: 0 문제 없고 대조 불가도 없으며 대조한 범위가 1개 이상, 1 문제 있음, 2 열 수 없음·차트 없음, 3 문제는 없으나 대조 불가가 있음.
"""
from __future__ import annotations

import argparse
import io
import json
import posixpath
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PR = "{http://schemas.openxmlformats.org/package/2006/relationships}"
MAX_PART = 16 * 1024 * 1024


def load(z: zipfile.ZipFile, name: str) -> ET.Element:
    if z.getinfo(name).file_size > MAX_PART:
        raise ValueError("파트가 너무 크다")
    data = z.read(name)
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise ValueError("DTD가 포함된 XML은 읽지 않는다")
    return ET.fromstring(data)


def col_num(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


def expand(ref: str):
    m = re.fullmatch(r"\$?([A-Z]+)\$?(\d+)(?::\$?([A-Z]+)\$?(\d+))?", ref.strip())
    if not m:
        return None
    c1, r1, c2, r2 = m.group(1), int(m.group(2)), m.group(3) or m.group(1), int(m.group(4) or m.group(2))
    if r2 < r1 or col_num(c2) < col_num(c1) or (r2 - r1 + 1) * (col_num(c2) - col_num(c1) + 1) > 10000:
        return None
    cells = []
    for r in range(r1, r2 + 1):
        for c in range(col_num(c1), col_num(c2) + 1):
            letters = ""
            n = c
            while n:
                n, rem = divmod(n - 1, 26)
                letters = chr(65 + rem) + letters
            cells.append(f"{letters}{r}")
    return cells if len(cells) <= 10000 else None


def workbook_cells(blob: bytes) -> dict[str, dict[str, str]]:
    """{시트이름: {셀: 값 문자열}}."""
    with zipfile.ZipFile(io.BytesIO(blob)) as wz:
        shared = []
        if "xl/sharedStrings.xml" in wz.namelist():
            shared = ["".join(t.text or "" for t in si.iter(M + "t")) for si in load(wz, "xl/sharedStrings.xml").iter(M + "si")]
        wb = load(wz, "xl/workbook.xml")
        rels = {r.get("Id"): r.get("Target") for r in load(wz, "xl/_rels/workbook.xml.rels")}
        out = {}
        for sh in wb.iter(M + "sheet"):
            target = rels.get(sh.get(R + "id"), "")
            path = posixpath.normpath(posixpath.join("xl", target)) if not target.startswith("/") else posixpath.normpath(target.lstrip("/"))
            cells = {}
            for c in load(wz, path).iter(M + "c"):
                v = c.find(M + "v")
                if v is None or v.text is None:
                    continue
                cells[c.get("r")] = shared[int(v.text)] if c.get("t") == "s" and int(v.text) < len(shared) else v.text
            out[sh.get("name")] = cells
        return out


def number_equal(a: str, b: str) -> bool:
    try:
        return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)))
    except ValueError:
        return a == b


def analyze(path: Path) -> dict:
    findings, unverifiable, charts, compared = [], [], 0, 0
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        for name in sorted(n for n in names if re.fullmatch(r"(ppt|word)/charts/chart\d+\.xml", n)):
            charts += 1
            root = load(z, name)
            ext = root.find(C + "externalData")
            rel_name = posixpath.join(posixpath.dirname(name), "_rels", posixpath.basename(name) + ".rels")
            blob = None
            if ext is not None and rel_name in names:
                for r in load(z, rel_name):
                    if r.get("Id") == ext.get(R + "id"):
                        target = posixpath.normpath(posixpath.join(posixpath.dirname(name), r.get("Target", "")))
                        if r.get("TargetMode") != "External" and target in names:
                            blob = z.read(target)
            if blob is None:
                findings.append({"code": "chart-no-workbook", "chart": name})
                continue
            try:
                book = workbook_cells(blob)
            except (zipfile.BadZipFile, KeyError, ValueError, ET.ParseError):
                unverifiable.append({"chart": name, "reason": "내장 통합문서를 읽지 못함"})
                continue
            for ref in [e for tag in ("numRef", "strRef") for e in root.iter(C + tag)]:
                f = ref.find(C + "f")
                cache = ref.find(C + "numCache") if ref.find(C + "numCache") is not None else ref.find(C + "strCache")
                if f is None or cache is None:
                    continue
                ref_text = f.text or ""
                m = re.fullmatch(r"'?([^'!]+)'?!(.+)", ref_text.strip())
                cells = expand(m.group(2)) if m else None
                if not m or cells is None or m.group(1) not in book:
                    unverifiable.append({"chart": name, "reason": f"수식 범위를 풀지 못함: {ref_text[:40]}"})
                    continue
                pts = {int(p.get("idx") or -1): (p.findtext(C + "v") or "") for p in cache.findall(C + "pt")}
                sheet = book[m.group(1)]
                compared += 1
                for idx, cached in pts.items():
                    if idx >= len(cells):
                        findings.append({"code": "cache-mismatch", "chart": name, "where": f"{ref_text[:40]} #{idx}", "note": "캐시 점이 범위보다 많다"})
                    elif cells[idx] not in sheet:
                        findings.append({"code": "cache-mismatch", "chart": name, "where": f"{m.group(1)}!{cells[idx]}", "note": "통합문서에 값이 없다"})
                    elif not number_equal(cached, sheet[cells[idx]]):
                        findings.append({"code": "cache-mismatch", "chart": name, "where": f"{m.group(1)}!{cells[idx]}", "note": f"캐시 {cached[:20]} / 통합문서 {sheet[cells[idx]][:20]}"})
    if charts == 0:
        raise ValueError("차트가 없다")
    return {"charts": charts, "compared_ranges": compared, "findings": findings, "unverifiable": unverifiable}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="차트 편집 가능성·캐시 일치 검사")
    ap.add_argument("file", type=Path)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        report = analyze(a.file)
    except (OSError, zipfile.BadZipFile, ValueError, KeyError, ET.ParseError) as exc:
        print(f"열 수 없음: {exc}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for x in report["findings"]:
            print(f"[{x['code']}] {x['chart']} {x.get('where', '')} {x.get('note', '')}".rstrip())
        for u in report["unverifiable"]:
            print(f"[대조 불가] {u['chart']} {u['reason']}")
        print(f"차트 {report['charts']}개, 문제 {len(report['findings'])}건, 대조 불가 {len(report['unverifiable'])}건. 렌더 결과를 대신하지 않는다.")
    if report["findings"]:
        return 1
    return 3 if (report["unverifiable"] or report["compared_ranges"] == 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
