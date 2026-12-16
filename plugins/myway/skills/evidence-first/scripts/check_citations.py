#!/usr/bin/env python3
"""보고서의 `경로:줄`·`경로:줄-줄`·`경로::심볼` 인용이 실제로 있는지 확인한다. 읽기 전용, 표준 라이브러리만 쓴다.

사용: python check_citations.py --report 보고서.md --root 저장소경로 [--context 5] [--json]

확인하는 것: 파일 존재(루트 밖 경로·`..` 탈출 거부), 줄 번호가 파일 길이 이내인지, 심볼 문자열이 파일에 나타나는지
(`경로:줄::심볼`이면 인용 줄 앞뒤 --context줄 안). '존재한다'까지만 보장하며 그 줄이 주장을 뒷받침하는지는 확인하지 않는다.
종료 코드: 0 모두 존재, 1 없는 인용이 있음, 2 입력 오류(루트·보고서를 읽을 수 없음, 인용이 하나도 없음).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

CITE = re.compile(r"`?(?P<path>(?:[\w.\-]+/)*[\w.\-]+\.[A-Za-z][A-Za-z0-9]{0,7})(?::(?P<a>\d+)(?:-(?P<b>\d+))?)?(?:::(?P<sym>[\w.$]+))?`?")
MAX_FILE = 8 * 1024 * 1024
WITH_POSITION = re.compile(r"[\w.\-/]+\.[A-Za-z0-9]{1,8}(?::\d+|::[\w.$]+)")


def extract(text: str) -> list[dict]:
    """위치(:줄 또는 ::심볼)가 붙은 인용만 뽑는다. 위치 없는 일반 파일 언급은 인용으로 보지 않는다."""
    seen, out = set(), []
    for m in CITE.finditer(text):
        if m.group("a") is None and m.group("sym") is None:
            continue
        if re.match(r"https?:", text[max(0, m.start() - 8): m.start()]) or "://" in text[max(0, m.start() - 4): m.start()]:
            continue
        key = (m.group("path"), m.group("a"), m.group("b"), m.group("sym"))
        if key in seen:
            continue
        seen.add(key)
        out.append({"path": m.group("path"), "start": int(m.group("a")) if m.group("a") else None,
                    "end": int(m.group("b")) if m.group("b") else None, "symbol": m.group("sym")})
    return out


def verify(cite: dict, root: Path, context: int) -> dict:
    row = {"cite": cite_text(cite), "status": "있음", "reason": ""}
    target = (root / cite["path"]).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return {**row, "status": "거부", "reason": "루트 밖 경로"}
    if not target.is_file():
        return {**row, "status": "없음", "reason": "파일이 없다"}
    if target.stat().st_size > MAX_FILE:
        return {**row, "status": "확인 못 함", "reason": "파일이 너무 크다"}
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    start, end = cite["start"], (cite["end"] if cite["end"] is not None else cite["start"])
    if start is not None:
        if start < 1 or end < start:
            return {**row, "status": "없음", "reason": "줄 번호가 올바르지 않다"}
        if end > len(lines):
            return {**row, "status": "없음", "reason": f"파일은 {len(lines)}줄이다"}
    if cite["symbol"]:
        window = lines if start is None else lines[max(0, start - 1 - context): end + context]
        if not any(cite["symbol"] in l for l in window):
            return {**row, "status": "없음", "reason": "심볼이 " + ("파일에" if start is None else f"인용 줄 ±{context}줄에") + " 나타나지 않는다"}
    return row


def cite_text(c: dict) -> str:
    s = c["path"]
    if c["start"] is not None:
        s += f":{c['start']}" + (f"-{c['end']}" if c["end"] else "")
    if c["symbol"]:
        s += f"::{c['symbol']}"
    return s


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="보고서 인용 위치 존재 확인")
    ap.add_argument("--report", required=True, type=Path)
    ap.add_argument("--root", required=True, type=Path)
    ap.add_argument("--context", type=int, default=5)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        root = a.root.resolve(strict=True)
        if not root.is_dir():
            raise OSError("루트가 폴더가 아니다")
        text = a.report.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"입력 오류: {exc}", file=sys.stderr)
        return 2
    cites = extract(text)
    if not cites:
        print("입력 오류: 위치가 붙은 인용(경로:줄 또는 경로::심볼)이 하나도 없다", file=sys.stderr)
        return 2
    rows = [verify(c, root, max(0, a.context)) for c in cites]
    bad = [r for r in rows if r["status"] != "있음"]
    if a.json:
        print(json.dumps({"checked": len(rows), "missing": len(bad), "rows": rows, "scope": "존재 확인이며 주장을 뒷받침하는지는 확인하지 않는다"}, ensure_ascii=False, indent=2))
    else:
        for r in bad:
            print(f"[{r['status']}] {r['cite']} {r['reason']}")
        print(f"인용 {len(rows)}건 중 문제 {len(bad)}건. 존재 확인이며 그 줄이 주장을 뒷받침하는지는 확인하지 않는다.")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
