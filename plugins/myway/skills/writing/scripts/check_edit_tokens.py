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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="original UTF-8 text file")
    parser.add_argument("--edited", required=True, help="edited UTF-8 text file")
    parser.add_argument("--protected", required=True, help="UTF-8 JSON array of explicit literal strings")
    parser.add_argument("--whole-tokens", action="store_true",
                        help="do not count a literal that sits inside a longer number or ASCII identifier")
    args = parser.parse_args(argv)
    try:
        source = read_utf8(args.source, MAX_TEXT_BYTES)
        edited = read_utf8(args.edited, MAX_TEXT_BYTES)
        protected = json.loads(read_utf8(args.protected, MAX_LIST_BYTES))
        rows = compare(source, edited, protected, whole_tokens=args.whole_tokens)
    except (OSError, UnicodeError, ValueError, RecursionError):
        print("Invalid or unreadable input; no comparison performed.", file=sys.stderr)
        return 2
    changed = sum(row["status"] == "CHANGED" for row in rows)
    print(json.dumps({"status": "MATCH" if not changed else "CHANGED", "items": rows,
                      "semantics": "NOT VERIFIED"}, ensure_ascii=False, indent=2))
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
