#!/usr/bin/env python3
"""브리프가 인용한 주소가 실제로 열람한 기록에 있는지 대조한다. 표준 라이브러리만 쓴다.

사용:
  python check_sources.py --brief brief.md --opened opened.txt [--json]

--opened: 열람 기록. 둘 중 하나의 형식을 받는다.
  1) 텍스트: 줄마다 주소 하나(# 주석 허용). 사용자가 직접 연 주소 목록도 이 형식으로 쓴다.
  2) Claude Code 대화 기록(JSONL): 가져오기·스크래핑 계열 도구 호출의 url 입력은 "열람"으로,
     검색 도구 결과에 나온 주소는 "검색 결과에만"으로 센다. 검색 도구 이름에 `search`가 들어간 호출을 검색으로 본다.
주소는 대소문자(호스트)·끝 슬래시·조각(#)·추적 매개변수(utm_*)를 무시하고 같게 본다.

판정: 열람 기록 있음 / 검색 결과에만 있음 / 열람 기록 없음. '기록 없음'은 읽지 않았다는 뜻이 아니라
이 기록에서는 확인되지 않는다는 뜻이다. 종료 코드: 0 인용 주소 전부 열람 기록 있음, 1 그렇지 않은 주소가 있음, 2 입력 오류.
열람 기록 있음은 열었다는 뜻이며 내용이 주장을 뒷받침한다는 뜻이 아니다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

URL = re.compile(r"https?://[^\s)>\]\"'`<]+")
OPEN_TOOL = re.compile(r"fetch|scrape|read_url|browse|navigate|open", re.I)
SEARCH_TOOL = re.compile(r"search", re.I)
MAX_BYTES = 32 * 1024 * 1024


def canonical(url: str) -> str:
    url = url.rstrip(".,;:")
    parts = urlsplit(url.strip())
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not k.lower().startswith("utm_")])
    path = parts.path.rstrip("/") or ""
    return f"{parts.hostname or ''}{':' + str(parts.port) if parts.port else ''}{path}{'?' + query if query else ''}".lower() if parts.hostname else url.lower()


def read_text(path: Path) -> str:
    data = path.read_bytes()
    if len(data) > MAX_BYTES:
        raise ValueError("파일이 너무 크다")
    return data.decode("utf-8")


def cited_urls(brief: str) -> list[str]:
    seen, out = set(), []
    for found in URL.findall(brief):
        key = canonical(found)
        if key not in seen:
            seen.add(key)
            out.append(found.rstrip(".,;:"))
    return out


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value)


URL_KEYS = {"url", "uri", "href", "urls"}


def _url_values(node):
    """도구 입력에서 주소 키(url·uri·href·urls)의 값만 모은다. prompt 같은 다른 필드의 주소는 열람으로 세지 않는다."""
    if isinstance(node, dict):
        for key, value in node.items():
            if str(key).lower() in URL_KEYS:
                yield from _strings(value)
            elif isinstance(value, (dict, list)):
                yield from _url_values(value)
    elif isinstance(node, list):
        for value in node:
            yield from _url_values(value)


def parse_log(text: str) -> tuple[set[str], set[str], str, int]:
    """(열람 주소, 검색 결과 주소, 형식 이름, 해석하지 못한 줄 수)."""
    opened: set[str] = set()
    searched: set[str] = set()
    lines = [l for l in text.splitlines() if l.strip()]
    if lines and lines[0].lstrip().startswith("{"):
        # 첫 줄이 JSON 객체면 대화 기록(JSONL)로 고정한다. 깨진 줄은 건너뛰고 센다(텍스트 모드로 바뀌지 않는다).
        records, bad = [], 0
        for line in lines:
            try:
                rec = json.loads(line)
                records.append(rec) if isinstance(rec, dict) else None
            except ValueError:
                bad += 1
        tool_names: dict[str, str] = {}
        for record in records:
            message = record.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    name = str(block.get("name", ""))
                    tool_names[str(block.get("id", ""))] = name
                    if OPEN_TOOL.search(name) and not SEARCH_TOOL.search(name):
                        for value in _url_values(block.get("input", {})):
                            for found in URL.findall(value):
                                opened.add(canonical(found))
                elif block.get("type") == "tool_result":
                    name = tool_names.get(str(block.get("tool_use_id", "")), "")
                    if SEARCH_TOOL.search(name):
                        for value in _strings(block.get("content", "")):
                            for found in URL.findall(value):
                                searched.add(canonical(found))
        return opened, searched, "대화 기록(JSONL)", bad
    for line in lines:
        if not line.lstrip().startswith("#"):
            for found in URL.findall(line):
                opened.add(canonical(found))
    return opened, searched, "텍스트", 0


def check(brief: str, log: str) -> dict:
    opened, searched, fmt, bad_lines = parse_log(log)
    rows = []
    for url in cited_urls(brief):
        key = canonical(url)
        status = "열람 기록 있음" if key in opened else ("검색 결과에만 있음" if key in searched else "열람 기록 없음")
        rows.append({"url": url, "status": status})
    has_date = bool(re.search(r"20\d\d[-./]\s?\d{1,2}[-./]\s?\d{1,2}|기준일", brief))
    bad = [r for r in rows if r["status"] != "열람 기록 있음"]
    return {"log_format": fmt, "unparsed_log_lines": bad_lines, "opened_in_log": len(opened), "cited": len(rows), "not_opened": len(bad),
            "rows": rows, "has_reference_date": has_date,
            "scope": "열람 기록과의 대조이며 내용이 주장을 뒷받침하는지는 확인하지 않는다"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="인용 주소와 열람 기록 대조")
    parser.add_argument("--brief", required=True, type=Path)
    parser.add_argument("--opened", required=True, type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        brief, log = read_text(args.brief), read_text(args.opened)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        print(f"입력 오류: {exc}", file=sys.stderr)
        return 2
    report = check(brief, log)
    if report["cited"] == 0:
        print("입력 오류: 브리프에 인용된 주소가 없다", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for row in report["rows"]:
            if row["status"] != "열람 기록 있음":
                print(f"[{row['status']}] {row['url']}")
        print(f"인용 {report['cited']}건 중 열람 기록 없음 또는 검색 결과에만 {report['not_opened']}건 (기록 형식: {report['log_format']}, 기록의 열람 주소 {report['opened_in_log']}건)")
        if report["unparsed_log_lines"]:
            print(f"경고: 열람 기록에서 해석하지 못한 줄 {report['unparsed_log_lines']}개(잘렸거나 깨진 기록일 수 있음)")
        if not report["has_reference_date"]:
            print("경고: 기준일 표기를 찾지 못했다")
        print(report["scope"])
    return 0 if report["not_opened"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
