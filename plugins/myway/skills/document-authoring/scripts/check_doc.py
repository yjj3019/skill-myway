#!/usr/bin/env python3
"""Markdown 문서의 구조·링크·절차 요소를 검사한다. 표준 라이브러리만 쓴다.

사용:
  python check_doc.py <문서.md> [--commands] [--json]

오류(종료 코드 1): 닫히지 않은 코드 블록, 열 수가 어긋난 표, 존재하지 않는 상대 경로 링크·이미지.
경고: 제목 단계 건너뜀, 여러 개의 H1, 비어 있는 절, 남은 자리표시자(TODO·TBD·XXX 등),
  절차 문서(제목에 절차·단계·설치·배포·운영·Steps·How to 등)에 결과 확인이나 실패 시 조치가 안 보임.
--commands: 셸 코드 블록의 첫 명령이 이 PC에서 실행 가능한지 정보로 낸다(PC마다 다르므로 오류가 아니다).
외부 링크(http·https), 앵커(#), mailto는 열지 않는다. 검사 통과는 형식·링크가 맞다는 뜻이며 내용의 정확성, 명령이 실제로
동작함, 독자가 이해함을 보증하지 않는다. 종료 코드: 0 오류 없음, 1 오류 있음, 2 입력 오류.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import unquote

HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FENCE_OPEN = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([\w+-]*)")
PLACEHOLDER = re.compile(r"\b(TODO|TBD|XXX|FIXME)\b|여기에 (?:입력|작성)|<여기|lorem ipsum", re.I)
PROCEDURE_TITLE = re.compile(r"절차|단계|설치|배포|운영|구성|설정|점검|Steps?|How to|Install|Deploy|Procedure|Runbook", re.I)
VERIFY = re.compile(r"확인|검증|Verify|Validation|결과|정상", re.I)
FAILURE = re.compile(r"실패|문제 해결|롤백|되돌리|복구|오류|Troubleshoot|Rollback|Failure|If .* fails", re.I)
SHELL_LANGS = {"bash", "sh", "shell", "console", "zsh", "powershell", "ps1", "cmd"}
SHELL_BUILTINS = {"cd", "export", "set", "echo", "source", "alias", "unset", "if", "for", "while", "exit", "read", "ulimit", "umask",
                  "sudo", "env", "time", "set-location", "write-host"}


def split_blocks(lines: list[str]):
    """코드 블록 밖 줄 목록(줄 번호 포함), 코드 블록 목록, 닫히지 않은 블록 시작 줄."""
    outside, blocks, open_block = [], [], None
    for number, line in enumerate(lines, 1):
        match = FENCE_OPEN.match(line)
        if open_block is None:
            if match and line.count(match.group(2)) >= 2 and line.rstrip().endswith(match.group(2)):
                outside.append((number, ""))  # 한 줄짜리 ```코드```는 블록이 아니다
            elif match:
                open_block = {"start": number, "fence": match.group(2), "lang": match.group(3).lower(), "lines": []}
            else:
                outside.append((number, line))
        else:
            if match and match.group(2)[0] == open_block["fence"][0] and len(match.group(2)) >= len(open_block["fence"]) and not match.group(3):
                blocks.append(open_block)
                open_block = None
            else:
                open_block["lines"].append(line)
    return outside, blocks, (open_block["start"] if open_block else None)


def table_errors(outside) -> list[str]:
    errors, run = [], []
    def flush():
        if len(run) >= 2 and re.match(r"^\s*\|?\s*:?-{2,}", run[1][1]):
            cols = [len(re.sub(r"\\\|", "", l).strip().strip("|").split("|")) for _, l in run]
            if len(set(cols)) > 1:
                errors.append(f"{run[0][0]}줄 표: 행마다 열 수가 다르다 {sorted(set(cols))}")
    for number, line in outside:
        if line.strip().startswith("|"):
            run.append((number, line))
        else:
            flush()
            run = []
    flush()
    return errors


def check(path: Path, commands: bool = False) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError("검사할 내용이 없다(빈 문서)")
    lines = text.splitlines()
    outside, blocks, unclosed = split_blocks(lines)
    errors: list[str] = []
    warnings: list[str] = []
    info: list[str] = []
    if unclosed:
        errors.append(f"{unclosed}줄에서 연 코드 블록이 닫히지 않았다")
    errors.extend(table_errors(outside))

    inline = re.compile(r"(`+)(?:(?!\1).)+?\1")
    for number, line in outside:
        for target in LINK.findall(inline.sub("", line)):
            if re.match(r"^(https?:|mailto:|#|tel:)", target):
                continue
            rel = unquote(target.split("#", 1)[0].split("?", 1)[0])
            if rel and not (path.parent / rel).exists():
                errors.append(f"{number}줄 링크 대상이 없다: {rel}")
        if PLACEHOLDER.search(line):
            warnings.append(f"{number}줄에 자리표시자가 남아 있다")

    headings = [(n, len(m.group(1)), m.group(2)) for n, l in outside if (m := HEADING.match(l))]
    if sum(1 for _, level, _ in headings if level == 1) > 1:
        warnings.append("H1이 여러 개다")
    previous = 0
    for number, level, title in headings:
        if previous and level > previous + 1:
            warnings.append(f"{number}줄 제목 단계가 건너뛴다(H{previous} 다음 H{level}): {title}")
        previous = level
    import bisect
    nonblank = [n for n, l in outside if l.strip()]  # outside는 줄 번호 오름차순
    block_starts = sorted(b["start"] for b in blocks)
    for index, (number, level, title) in enumerate(headings):
        nxt = headings[index + 1][0] if index + 1 < len(headings) else len(lines) + 1
        body = bisect.bisect_left(nonblank, nxt) - bisect.bisect_right(nonblank, number)
        in_block = bisect.bisect_left(block_starts, nxt) - bisect.bisect_right(block_starts, number) > 0
        if not body and not in_block and not (index + 1 < len(headings) and headings[index + 1][1] > level):
            warnings.append(f"{number}줄 절이 비어 있다: {title}")

    procedural = [t for _, _, t in headings if PROCEDURE_TITLE.search(t)] or ([] if not PROCEDURE_TITLE.search(path.stem) else [path.stem])
    if procedural:
        if not VERIFY.search(text):
            warnings.append("절차 문서로 보이는데 결과를 확인하는 방법이 보이지 않는다")
        if not FAILURE.search(text):
            warnings.append("절차 문서로 보이는데 실패했을 때의 조치(문제 해결·롤백)가 보이지 않는다")

    if commands:
        for block in blocks:
            if block["lang"] not in SHELL_LANGS:
                continue
            for line in block["lines"]:
                token = re.sub(r"^\s*(\$|PS>|>)\s*", "", line).strip().split(" ")[0] if line.strip() and not line.strip().startswith("#") else ""
                if not token or "=" in token or token.lower() in SHELL_BUILTINS or token.startswith(("./", "/", "~", "\\", "$", "<", "{", "|")):
                    continue
                if shutil.which(token) is None:
                    info.append(f"{block['start']}줄 블록: `{token}` 명령이 이 PC에서 찾아지지 않는다(다른 환경용일 수 있음)")
    return {"path": str(path), "errors": errors, "warnings": warnings, "info": info,
            "stats": {"lines": len(lines), "headings": len(headings), "code_blocks": len(blocks)},
            "scope": "형식·링크 검사이며 내용 정확성·명령 동작·독자 이해는 확인하지 않는다"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown 문서 검사")
    parser.add_argument("document", type=Path)
    parser.add_argument("--commands", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = check(args.document, commands=args.commands)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        print(f"입력 오류: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for key, label in (("errors", "오류"), ("warnings", "경고"), ("info", "정보")):
            for item in report[key]:
                print(f"{label}: {item}")
        print(f"오류 {len(report['errors'])}건, 경고 {len(report['warnings'])}건 {report['stats']}")
        print(report["scope"])
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
