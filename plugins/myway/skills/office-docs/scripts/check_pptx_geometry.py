#!/usr/bin/env python3
"""PPTX 슬라이드의 도형 기하를 구조에서 읽어 화면 밖·겹침·작은 글자·넘침 추정·전면 이미지를 찾는다. 표준 라이브러리만 쓴다.

사용: python check_pptx_geometry.py 파일.pptx [--min-pt 10] [--json]

검사(슬라이드 XML의 좌표를 읽을 뿐 렌더하지 않는다):
  out-of-bounds    도형이 슬라이드 밖으로 나감
  overlap          글자가 든 두 도형의 겹침이 작은 쪽 넓이의 20% 초과(후보)
  small-text       글자 크기가 --min-pt 미만
  overflow-estimate 글자 양으로 추정한 높이가 도형 높이를 넘음(한글 1em, 영문 0.55em, 줄 높이 1.2배의 거친 추정)
  full-image-slide 그림 하나가 슬라이드의 90% 이상을 덮음(편집 불가한 이미지 슬라이드 후보)
  position-inherited 좌표가 레이아웃에서 상속돼 이 검사로 알 수 없는 도형 수(계산 불가로 따로 센다)
렌더한 결과를 대신하지 않는다. 넘침 추정 계수는 렌더 비교로 보정되지 않은 값이므로 '추정'이다.
종료 코드: 0 발견 없음, 1 발견 있음, 2 열 수 없음·형식 오류, 3 발견은 없으나 좌표를 알 수 없는(상속·그룹) 도형이 있어 일부만 검사함. 0은 '시각적으로 문제 없음'이 아니다.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main", "p": "http://schemas.openxmlformats.org/presentationml/2006/main"}
EMU_PT = 12700
MAX_PART = 16 * 1024 * 1024
MAX_SLIDES = 500
MAX_FINDINGS = 200


def read_part(z: zipfile.ZipFile, name: str) -> ET.Element:
    info = z.getinfo(name)
    if info.file_size > MAX_PART:
        raise ValueError("파트가 너무 크다: " + name)
    data = z.read(name)
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise ValueError("DTD가 포함된 XML은 읽지 않는다")
    return ET.fromstring(data)


def slide_size(z) -> tuple[int, int]:
    root = read_part(z, "ppt/presentation.xml")
    sz = root.find("p:sldSz", NS)
    if sz is None:
        raise ValueError("슬라이드 크기를 읽을 수 없다")
    return int(sz.get("cx")), int(sz.get("cy"))


def shapes(slide: ET.Element):
    tree = slide.find("p:cSld/p:spTree", NS)
    if tree is None:
        return []
    out = []
    for el in tree:
        tag = el.tag.split("}")[1]
        if tag not in ("sp", "pic", "graphicFrame", "grpSp", "cxnSp"):
            continue
        xfrm = el.find("p:spPr/a:xfrm", NS) if tag in ("sp", "pic", "cxnSp") else (el.find("p:xfrm", NS) if tag == "graphicFrame" else el.find("p:grpSpPr/a:xfrm", NS))
        box = None
        if xfrm is not None:
            off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
            if off is not None and ext is not None:
                box = (int(off.get("x")), int(off.get("y")), int(ext.get("cx")), int(ext.get("cy")))
        name_el = el.find(".//p:cNvPr", NS)
        out.append({"tag": tag, "box": box, "name": (name_el.get("name") if name_el is not None else tag), "el": el})
    return out


def text_stats(el: ET.Element):
    """(글자 수가 있는지, 문단별 (CJK 수, 기타 수), 최소 글자 크기 pt, 대표 크기 pt)."""
    paras, sizes = [], []
    for p in el.findall(".//a:p", NS):
        cjk = other = 0
        psize = None
        for r in p.findall("a:r", NS):
            t = r.findtext("a:t", default="", namespaces=NS)
            rpr = r.find("a:rPr", NS)
            sz = int(rpr.get("sz")) / 100 if rpr is not None and rpr.get("sz") else None
            if sz:
                sizes.append(sz)
                psize = max(psize or 0, sz)
            for ch in t:
                if "가" <= ch <= "힣" or "぀" <= ch <= "ヿ" or "一" <= ch <= "鿿":
                    cjk += 1
                elif not ch.isspace():
                    other += 1
        if cjk or other:
            paras.append((cjk, other, psize))
    return paras, sizes


def estimate_height_pt(paras, width_pt: float, default_pt: float = 18.0) -> float:
    total = 0.0
    for cjk, other, psize in paras:
        size = psize or default_pt
        line_w = cjk * size + other * size * 0.55
        lines = max(1, math.ceil(line_w / max(width_pt, 1)))
        total += lines * size * 1.2
    return total


def inter(a, b) -> float:
    x = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    y = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    return x * y


def analyze(path: Path, min_pt: float = 10.0) -> dict:
    findings, inherited = [], 0
    with zipfile.ZipFile(path) as z:
        sw, sh = slide_size(z)
        names = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.findall(r"\d+", n)[-1]))
        if not names:
            raise ValueError("슬라이드가 없다")
        if len(names) > MAX_SLIDES:
            raise ValueError("슬라이드가 너무 많다")
        for n in names:
            idx = int(re.findall(r"\d+", n)[-1])
            items = shapes(read_part(z, n))
            texty = []
            for s in items:
                if s["box"] is None:
                    inherited += 1  # 그룹 포함: 좌표를 이 검사로 알 수 없는 도형
                    if s["tag"] == "sp":
                        _, sizes0 = text_stats(s["el"])
                        if sizes0 and min(sizes0) < min_pt:
                            findings.append({"slide": idx, "code": "small-text", "shape": s["name"], "note": f"{min(sizes0):g}pt"})
                    continue
                x, y, w, h = s["box"]
                if x < 0 or y < 0 or x + w > sw or y + h > sh:
                    findings.append({"slide": idx, "code": "out-of-bounds", "shape": s["name"]})
                if s["tag"] == "pic" and w * h >= 0.9 * sw * sh:
                    findings.append({"slide": idx, "code": "full-image-slide", "shape": s["name"]})
                if s["tag"] == "sp":
                    paras, sizes = text_stats(s["el"])
                    if paras:
                        texty.append(s)
                        if sizes and min(sizes) < min_pt:
                            findings.append({"slide": idx, "code": "small-text", "shape": s["name"], "note": f"{min(sizes):g}pt"})
                        width_pt = max(w / EMU_PT - 14.4, 1)
                        need = estimate_height_pt(paras, width_pt)
                        if need > h / EMU_PT - 7.2 and need > 0:
                            findings.append({"slide": idx, "code": "overflow-estimate", "shape": s["name"], "note": f"추정 {need:.0f}pt > 도형 {h / EMU_PT:.0f}pt"})
            for i in range(len(texty)):
                for j in range(i + 1, len(texty)):
                    a, b = texty[i]["box"], texty[j]["box"]
                    small = min(a[2] * a[3], b[2] * b[3])
                    if small and inter(a, b) > 0.2 * small:
                        findings.append({"slide": idx, "code": "overlap", "shape": f"{texty[i]['name']} / {texty[j]['name']}"})
    truncated = len(findings) > MAX_FINDINGS
    return {"slides": len(names), "slide_size_emu": [sw, sh], "findings": findings[:MAX_FINDINGS], "findings_truncated": truncated,
            "findings_total": len(findings), "position_inherited": inherited}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="PPTX 기하 검사")
    ap.add_argument("pptx", type=Path)
    ap.add_argument("--min-pt", type=float, default=10.0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        report = analyze(a.pptx, a.min_pt)
    except (OSError, zipfile.BadZipFile, ValueError, KeyError, ET.ParseError) as exc:
        print(f"열 수 없음: {exc}", file=sys.stderr)
        return 2
    f = report["findings"]
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for x in f:
            print(f"[{x['code']}] 슬라이드 {x['slide']} {x['shape']} {x.get('note', '')}".rstrip())
        print(f"슬라이드 {report['slides']}장, 발견 {report['findings_total']}건(출력 {len(f)}건), 좌표를 알 수 없어 계산 못 한 도형 {report['position_inherited']}개. 렌더 결과를 대신하지 않는다.")
    if f:
        return 1
    return 3 if report["position_inherited"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
