#!/usr/bin/env python3
"""RPM EVR(epoch:version-release) 비교기. 표준 라이브러리만 쓴다.

사용:
  python evr_compare.py "0:5.14.0-427.13.1.el9_4" "0:5.14.0-503.11.1.el9_5"
  python evr_compare.py --json A B

종료 코드: 0 비교 완료, 2 입력 오류(비교하지 않음).
결과는 A가 B보다 오래됐으면 -1, 같으면 0, 새로우면 1이다.

구현은 rpm-version(7) 설명(https://rpm.org/docs/latest/man/rpm-version.7, 2026-12-15에 읽음)의 비교 규칙을
보고 조각 나누기 후 비교 방식으로 새로 썼고 rpm 소스 코드를 옮기지 않았다. 규칙: 연속한 숫자와 연속한 문자가 각각
한 조각이고 구분 문자는 비교하지 않으며, 숫자는 앞자리 0을 무시한 정수로 비교하고 숫자 조각이 문자 조각보다 새것이다.
`~`는 오래된 쪽, `^`는 조각이 더 있는 일반 문자열보다는 오래되고 끝난 문자열보다는 새로운 쪽이다. epoch를 뺀 값은 0이다.
시험은 실제 `rpm` 6.0.2의 비교 출력과 대조한다(tests/test_evr_compare.py). RHEL이 싣는 rpm 버전과의 일치는 확인하지 못했다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

ARCH_SUFFIX = re.compile(r"\.(x86_64|noarch|aarch64|s390x|ppc64le|i[3-6]86|src)$")
EPOCH = re.compile(r"^([0-9]+):(.*)$")


TOKEN = re.compile(r"[~^]|[0-9]+|[A-Za-z]+")


def _tokens(text: str) -> list[tuple[str, str]]:
    out = []
    for piece in TOKEN.findall(text):
        kind = "op" if piece in ("~", "^") else ("num" if piece.isdigit() else "alpha")
        out.append((kind, piece))
    return out


def vercmp(a: str, b: str) -> int:
    """version 또는 release 문자열 하나를 RPM 규칙으로 비교한다."""
    ta, tb = _tokens(a), _tokens(b)
    for index in range(max(len(ta), len(tb))):
        left = ta[index] if index < len(ta) else None
        right = tb[index] if index < len(tb) else None
        if (left and left[1] == "~") or (right and right[1] == "~"):
            if left == right:
                continue
            return -1 if left and left[1] == "~" else 1
        if (left and left[1] == "^") or (right and right[1] == "^"):
            if left is None:
                return -1
            if right is None:
                return 1
            if left == right:
                continue
            return -1 if left[1] == "^" else 1
        if left is None:
            return -1
        if right is None:
            return 1
        if left[0] != right[0]:
            return 1 if left[0] == "num" else -1
        if left[0] == "num":
            x, y = int(left[1]), int(right[1])
        else:
            x, y = left[1], right[1]
        if x != y:
            return 1 if x > y else -1
    return 0


def parse_evr(text: str) -> tuple[int, str, str]:
    """`[epoch:]version-release`를 나눈다. 형식이 맞지 않으면 ValueError."""
    raw = text.strip()
    if not raw or any(ch.isspace() for ch in raw):
        raise ValueError(f"빈 값이거나 공백이 있다: {text!r}")
    epoch = 0
    match = EPOCH.match(raw)
    if match:
        epoch = int(match.group(1))
        raw = match.group(2)
    elif ":" in raw:
        raise ValueError(f"epoch는 숫자여야 한다(패키지 이름이 붙었다면 이름을 뺀다): {text!r}")
    if "-" not in raw:
        raise ValueError(f"release가 없다(version-release 필요): {text!r}")
    version, release = raw.rsplit("-", 1)
    if "-" in version:
        raise ValueError(f"패키지 이름을 뺀 EVR만 받는다(version에 하이픈이 있음): {text!r}")
    if not version or not release:
        raise ValueError(f"version 또는 release가 비어 있다: {text!r}")
    if ARCH_SUFFIX.search(release):
        raise ValueError(f"아키텍처 접미사를 뺀 EVR만 받는다: {text!r}")
    return epoch, version, release


def compare(a: str, b: str) -> dict:
    ea, va, ra = parse_evr(a)
    eb, vb, rb = parse_evr(b)
    if ea != eb:
        result = 1 if ea > eb else -1
        decided = "epoch"
    else:
        result = vercmp(va, vb)
        decided = "version"
        if result == 0:
            result = vercmp(ra, rb)
            decided = "release" if result else "equal"
    return {
        "a": {"epoch": ea, "version": va, "release": ra},
        "b": {"epoch": eb, "version": vb, "release": rb},
        "result": result,
        "relation": {-1: "<", 0: "=", 1: ">"}[result],
        "decided_by": decided,
        "method": "rpm-compatible evr_compare.py (rpm 6.0.2 vercmp와 시험 대조)",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RPM EVR 비교")
    parser.add_argument("a")
    parser.add_argument("b")
    parser.add_argument("--json", action="store_true", help="JSON으로 출력")
    args = parser.parse_args(argv)
    try:
        report = compare(args.a, args.b)
    except ValueError as exc:
        print(f"입력 오류: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"{args.a} {report['relation']} {args.b}  (결정: {report['decided_by']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
