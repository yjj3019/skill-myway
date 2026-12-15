#!/usr/bin/env python3
"""Compare explicitly supplied literal strings in two UTF-8 texts.

Only occurrence counts are checked; semantic preservation is not established.
By default a literal is counted wherever it appears, so `3명` is also found inside `13명`.
`--whole-tokens` leaves out places where the literal is part of a longer number or ASCII identifier.
The report deliberately excludes the input texts and protected strings.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DIGITS = "0123456789"
WORD = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_"
MAX_TEXT_BYTES = 8 * 1024 * 1024
MAX_LIST_BYTES = 256 * 1024
MAX_ITEMS = 256
MAX_ITEM_CHARS = 4096


def read_utf8(path: str, limit: int) -> str:
    with Path(path).open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("input size limit exceeded")
    return data.decode("utf-8")


def whole_pattern(item: str) -> re.Pattern:
    """`item`이 더 긴 수치나 식별자의 일부로 들어간 자리는 세지 않는 패턴을 만든다.

    숫자로 시작하면 앞에 숫자, 부호, 소수점·자릿수 구분이 붙은 자리를 뺀다(`13명` 안의 `3명`, `-3`, `1,3`).
    숫자로 끝나면 뒤에 숫자가 이어지는 자리를 뺀다(`2.10` 안의 `2.1`, `3.5` 안의 `3`).
    ASCII 글자·밑줄로 시작하거나 끝나면 그쪽에 ASCII 영숫자·밑줄이 붙은 자리를 뺀다.
    한글이나 기호로 시작·끝나는 쪽에는 조건을 두지 않는다(`3명을`은 `3명`으로 센다).
    """
    first, last = item[0], item[-1]
    left = right = ""
    if first in DIGITS:
        left = r"(?<![0-9])(?<![0-9][.,])(?<![-+])"
    elif first in WORD:
        left = r"(?<![0-9A-Za-z_])"
    if last in DIGITS:
        right = r"(?![0-9])(?![.,][0-9])"
    elif last in WORD:
        right = r"(?![0-9A-Za-z_])"
    return re.compile(left + re.escape(item) + right)


def compare(source: str, edited: str, protected: object, whole_tokens: bool = False) -> list[dict]:
    if not isinstance(protected, list) or not 1 <= len(protected) <= MAX_ITEMS:
        raise ValueError("protected list must contain 1 to 256 items")
    if any(not isinstance(item, str) or not item or len(item) > MAX_ITEM_CHARS for item in protected):
        raise ValueError("protected items must be nonempty strings of at most 4096 characters")
    if len(set(protected)) != len(protected):
        raise ValueError("duplicate protected item")
    rows = []
    for index, item in enumerate(protected, 1):
        if whole_tokens:
            pattern = whole_pattern(item)
            before, after = len(pattern.findall(source)), len(pattern.findall(edited))
        else:
            before, after = source.count(item), edited.count(item)
        if before == 0:
            raise ValueError("protected item absent from source")
        rows.append({"index": index, "source_count": before, "edited_count": after,
                     "status": "MATCH" if before == after else "CHANGED"})
    return rows


UNITS = ("개월", "만원", "시간", "퍼센트", "명", "건", "개", "대", "곳", "회", "번", "초", "분", "일", "주", "월", "년", "원", "억", "만", "배", "%",
         "ms", "KB", "MB", "GB", "TB", "kB", "Hz", "px", "s")
NUMBER = re.compile(r"(?<![0-9A-Za-z_])[-+]?\d[\d,]*(?:\.\d+)?(?:" + "|".join(re.escape(u) for u in UNITS) + r")?")
INLINE_CODE = re.compile(r"`([^`\n]{1,200})`")
URL = re.compile(r"https?://[^\s)>\]\"'`]+")
FENCE = re.compile(r"^```[^\n]*\n(.*?)^```[ \t]*$", re.S | re.M)
NEGATION = ("않", "없", "아니", "못", "불가", "금지", "never", "not ", "no ", "n't")


def extract_protected(source: str) -> list[tuple[str, str]]:
    """원문에서 보호할 문자열을 자동으로 뽑는다. (종류, 문자열) 목록. 중복은 한 번만 낸다.

    종류: number(단위가 붙은 수치), code(인라인 코드), command(코드블록의 줄과 `$ ` 줄), url.
    부정 표현은 문장을 고쳐 쓰면 횟수가 정당하게 달라지므로 여기서 뽑지 않고 negation_signals로 따로 센다.
    """
    found: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(kind: str, value: str) -> None:
        value = value.strip()
        if value and len(value) <= MAX_ITEM_CHARS and value not in seen:
            seen.add(value)
            found.append((kind, value))

    for match in URL.finditer(source):
        add("url", match.group(0).rstrip(".,;"))
    for block in FENCE.findall(source):
        for line in block.splitlines():
            add("command", line)
    for line in source.splitlines():
        if line.startswith("$ "):
            add("command", line)
    for match in INLINE_CODE.finditer(source):
        add("code", match.group(1))
    stripped = URL.sub(" ", INLINE_CODE.sub(" ", FENCE.sub(" ", source)))
    for match in NUMBER.finditer(stripped):
        add("number", match.group(0).rstrip(".,"))
    return found


def negation_signals(source: str, edited: str) -> list[dict]:
    """부정 표현 개수의 전후 차이. 판정이 아니라 사람이 볼 신호다."""
    rows = []
    for word in NEGATION:
        before, after = source.lower().count(word), edited.lower().count(word)
        if before != after:
            rows.append({"marker": word.strip(), "source_count": before, "edited_count": after})
    return rows


def compare_auto(source: str, edited: str, show_items: bool = False) -> dict:
    items = extract_protected(source)
    truncated = len(items) > MAX_ITEMS
    rows = []
    for index, (kind, value) in enumerate(items[:MAX_ITEMS], 1):
        pattern = whole_pattern(value)
        before, after = len(pattern.findall(source)), len(pattern.findall(edited))
        if before == 0:
            continue
        row = {"index": index, "kind": kind, "source_count": before, "edited_count": after,
               "status": "MATCH" if before == after else "CHANGED"}
        if show_items:
            row["item"] = value
        rows.append(row)
    return {"items": rows, "truncated": truncated, "negation_signals": negation_signals(source, edited)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="original UTF-8 text file")
    parser.add_argument("--edited", required=True, help="edited UTF-8 text file")
    parser.add_argument("--protected", help="UTF-8 JSON array of explicit literal strings")
    parser.add_argument("--auto", action="store_true",
                        help="extract numbers with units, inline code, command lines and URLs from the source automatically")
    parser.add_argument("--show-items", action="store_true", help="with --auto, print the extracted strings")
    parser.add_argument("--whole-tokens", action="store_true",
                        help="do not count a literal that sits inside a longer number or ASCII identifier")
    args = parser.parse_args(argv)
    try:
        if not args.protected and not args.auto:
            raise ValueError("--protected or --auto is required")
        source = read_utf8(args.source, MAX_TEXT_BYTES)
        edited = read_utf8(args.edited, MAX_TEXT_BYTES)
        if args.auto:
            report = compare_auto(source, edited, show_items=args.show_items)
            rows = report["items"]
            if args.protected:
                explicit = compare(source, edited, json.loads(read_utf8(args.protected, MAX_LIST_BYTES)),
                                   whole_tokens=args.whole_tokens)
                rows = rows + [{**row, "kind": "explicit"} for row in explicit]
        else:
            rows = compare(source, edited, json.loads(read_utf8(args.protected, MAX_LIST_BYTES)),
                           whole_tokens=args.whole_tokens)
            report = {}
    except (OSError, UnicodeError, ValueError, RecursionError):
        print("Invalid or unreadable input; no comparison performed.", file=sys.stderr)
        return 2
    changed = sum(row["status"] == "CHANGED" for row in rows)
    out = {"status": "MATCH" if not changed else "CHANGED", "items": rows, "semantics": "NOT VERIFIED"}
    if args.auto:
        out["truncated"] = report["truncated"]
        out["negation_signals"] = report["negation_signals"]
        out["note"] = "negation_signals는 판정이 아니라 사람이 볼 신호이며 종료 코드에 영향을 주지 않는다"
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
