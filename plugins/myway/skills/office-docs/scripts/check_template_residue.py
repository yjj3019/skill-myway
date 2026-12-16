#!/usr/bin/env python3
"""양식을 채운 PPTX·DOCX에 양식의 자리표시 문구가 남았는지 찾는다. 표준 라이브러리만 쓴다.

사용: python check_template_residue.py 결과.pptx [--template 양식.pptx] [--json]

검사:
  placeholder-phrase  흔한 자리표시 문구(Click to edit, 클릭하여, Lorem ipsum, 여기에 입력, TODO, XXX, OO 등)가 본문·노트·차트 제목에 있음
  template-text-kept  --template을 주면, 양식에 있던 문구(4자 이상, 숫자만 아님)가 결과에 그대로 남음(양식의 고정 문구는 --keep으로 제외)
장소는 슬라이드·노트·차트(PPTX), 본문·머리글·바닥글(DOCX)이다. 위치는 파트 이름과 순번으로만 보고하고 문구 전문은 80자까지만 출력한다.
렌더 결과를 대신하지 않으며, 통과는 이 목록의 문구가 없다는 뜻이다. 종료 코드: 0 없음, 1 있음, 2 열 수 없음·형식 오류.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

PARTS = {
    "pptx": re.compile(r"ppt/(slides/slide|notesSlides/notesSlide|charts/chart)\d+\.xml$"),
    "docx": re.compile(r"word/(document|header\d+|footer\d+|footnotes|endnotes)\.xml$"),
}
TEXT_TAGS = ("{http://schemas.openxmlformats.org/drawingml/2006/main}t", "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t",
             "{http://schemas.openxmlformats.org/drawingml/2006/chart}v")
PLACEHOLDER = re.compile(
    r"click to (edit|add)|클릭하여|마스터 (제목|텍스트)|lorem ipsum|your (text|title|name) here|insert (text|title) here|"
    r"여기에\s*(입력|작성|제목)|내용을 입력|제목을 입력|\bTODO\b|\bTBD\b|\bXXX+\b|\bFIXME\b|○○|OO(회사|기관|팀|님)|\[[^\]]{0,20}(입력|작성)[^\]]{0,10}\]|"
    r"<[^<>]{1,20}(입력|작성)[^<>]*>", re.I)
MAX_PART = 16 * 1024 * 1024


def kind_of(path: Path) -> str:
    ext = path.suffix.lower().lstrip(".")
    if ext not in PARTS:
        raise ValueError("pptx 또는 docx만 지원한다")
    return ext


def texts(path: Path) -> list[tuple[str, int, str]]:
    kind, out = kind_of(path), []
    with zipfile.ZipFile(path) as z:
        for name in sorted(n for n in z.namelist() if PARTS[kind].search(n)):
            info = z.getinfo(name)
            if info.file_size > MAX_PART:
                raise ValueError("파트가 너무 크다")
            data = z.read(name)
            if b"<!DOCTYPE" in data[:2048] or b"<!ENTITY" in data[:4096]:
                raise ValueError("DTD가 포함된 XML은 읽지 않는다")
            root = ET.fromstring(data)
            for i, el in enumerate((e for e in root.iter() if e.tag in TEXT_TAGS), 1):
                if el.text and el.text.strip():
                    out.append((name, i, el.text.strip()))
    if not out:
        raise ValueError("읽을 본문이 없다")
    return out


def analyze(result: Path, template: Path | None = None, keep: list[str] | None = None) -> dict:
    found = []
    got = texts(result)
    for part, i, t in got:
        if PLACEHOLDER.search(t):
            found.append({"code": "placeholder-phrase", "where": f"{part}#{i}", "text": t[:80]})
    if template is not None:
        if kind_of(template) != kind_of(result):
            raise ValueError("양식과 결과의 형식이 다르다")
        keep_set = {k.strip() for k in (keep or [])}
        have = {t for _, _, t in got}
        seen = set()
        for _, _, t in texts(template):
            if len(t) >= 4 and not re.fullmatch(r"[\d\s.,%:/-]+", t) and t not in keep_set and t in have and t not in seen:
                seen.add(t)
                found.append({"code": "template-text-kept", "where": "양식과 동일", "text": t[:80]})
    return {"texts_read": len(got), "findings": found}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="양식 잔여 문구 검사")
    ap.add_argument("result", type=Path)
    ap.add_argument("--template", type=Path)
    ap.add_argument("--keep", action="append", default=[], help="양식에서 일부러 남긴 고정 문구(여러 번 지정 가능)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        report = analyze(a.result, a.template, a.keep)
    except (OSError, zipfile.BadZipFile, ValueError, KeyError, ET.ParseError) as exc:
        print(f"열 수 없음: {exc}", file=sys.stderr)
        return 2
    f = report["findings"]
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for x in f:
            print(f"[{x['code']}] {x['where']} {x['text']!r}")
        print(f"읽은 문구 {report['texts_read']}개, 발견 {len(f)}건. 렌더 결과를 대신하지 않는다.")
    return 1 if f else 0


if __name__ == "__main__":
    raise SystemExit(main())
