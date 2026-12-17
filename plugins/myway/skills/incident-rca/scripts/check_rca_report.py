#!/usr/bin/env python3
"""RCA 보고서(references/report-format.md 골격)의 내부 모순을 찾는다. 표준 라이브러리만 쓴다.

사용: python check_rca_report.py 보고서.md [--json]

검사 항목(문서 안의 일관성만 본다):
  timeline-time-invalid   존재하지 않는 시각(24:00, 02-30, 범위 밖 시간대)
  timeline-date-missing   타임라인 시각에 날짜가 없음
  timeline-order          시각이 앞선 행보다 이르다
  timeline-tz-mixed       시간대 표기가 행마다 다르다
  timeline-no-evidence    타임라인 행의 근거가 비었거나 '확인 필요'
  elapsed-mismatch        요약·영향의 경과 시간이 타임라인에서 다시 계산한 어떤 두 시각의 차와도 맞지 않음
  elapsed-premise-missing 경과 시간을 말하는데 타임라인에 날짜가 전부 있지 않아 계산할 수 없음
  fact-no-source          확인된 사실 항목에 출처(괄호)가 없음
  hypothesis-no-support   판정이 채택인데 지지 증거가 비었음
  confidence-thin         신뢰도 높음인데 확인된 사실이 2개 미만
  action-done-unchecked   상태가 완료인데 확인 방법이 비었음
종료 코드: 0 발견 없음, 1 발견 있음, 2 형식을 지원하지 않거나 읽을 수 없음(판정 못 함).
0은 '문서 안의 내용이 서로 맞는다'는 뜻일 뿐 원인 판단이 옳다는 뜻이 아니다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

DT = re.compile(r"(?:(\d{4})[-./](\d{1,2})[-./](\d{1,2})[ T]+)?(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(Z|UTC|KST|[+-]\d{2}:?\d{2})?")
EMPTY = {"", "-", "—", "확인 필요", "미확인", "없음", "n/a"}
TZ_OFFSET = {"UTC": 0, "Z": 0, "KST": 9}


def sections(text: str) -> dict[int, list[str]]:
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^##\s+(\d+)\.", line)
        if m:
            cur = int(m.group(1))
            out[cur] = []
        elif cur is not None:
            out[cur].append(line)
    return out


def table_with_header(lines: list[str]) -> tuple[list[str], list[list[str]]]:
    rows = []
    for line in lines:
        s = line.strip()
        if s.startswith("|") and not re.match(r"^\|[\s:|-]+\|?$", s):
            rows.append([c.strip() for c in s.strip("|").split("|")])
    return (rows[0], rows[1:]) if rows else ([], [])


def table(lines: list[str]) -> list[list[str]]:
    return table_with_header(lines)[1]


def parse_time(cell: str):
    m = DT.search(cell)
    if not m:
        return None
    y, mo, d, h, mi, s, tz = m.groups()
    if int(h) > 23 or int(mi) > 59 or int(s or 0) > 59:
        return {"invalid": True}
    if y:
        try:
            datetime(int(y), int(mo), int(d))
        except ValueError:
            return {"invalid": True}
    off = None
    if tz:
        off = TZ_OFFSET.get(tz.upper(), None)
        if off is None:
            sign = 1 if tz[0] == "+" else -1
            digits = tz[1:].replace(":", "")
            off = sign * (int(digits[:2]) + int(digits[2:] or 0) / 60)
            if abs(off) > 14:
                return {"invalid": True}
    return {"date": (int(y), int(mo), int(d)) if y else None, "h": int(h), "m": int(mi), "s": int(s or 0), "tz": tz.upper() if tz else None, "off": off}


def to_dt(t):
    y, mo, d = t["date"]
    zone = timezone(timedelta(hours=t["off"] or 0))
    return datetime(y, mo, d, t["h"], t["m"], t["s"], tzinfo=zone)


def claims(text: str) -> list[tuple[float, str]]:
    found = []
    consumed = []
    for m in re.finditer(r"(약\s*)?(\d+)\s*시간\s*(\d+)\s*분", text):
        ctx = text[max(0, m.start() - 12): m.end() + 12]
        consumed.append((m.start(), m.end()))
        if re.search(r"지속|경과|걸렸|소요|총|동안|영향", ctx):
            found.append((int(m.group(2)) * 60 + int(m.group(3)), m.group(0)))
    for m in re.finditer(r"(약\s*)?(\d+(?:\.\d+)?)\s*(분|시간)", text):
        if any(a <= m.start() < b for a, b in consumed):
            continue
        ctx = text[max(0, m.start() - 12): m.end() + 12]
        if re.search(r"지속|경과|걸렸|소요|총|동안|영향", ctx):
            minutes = float(m.group(2)) * (60 if m.group(3) == "시간" else 1)
            found.append((minutes, m.group(0)))
    return found


def check(text: str) -> tuple[list[dict], bool]:
    sec = sections(text)
    if 3 not in sec or 4 not in sec:
        return [], False
    f: list[dict] = []

    def add(code, where, note=""):
        f.append({"code": code, "where": where, "note": note})

    header, rows = table_with_header(sec[3])
    tcol = next((i for i, h in enumerate(header) if "시각" in h or "시간" in h or h.lower() in ("time", "timestamp")), 0)
    ecol = next((i for i, h in enumerate(header) if "근거" in h or h.lower() == "evidence"), 2)
    times = []
    for i, row in enumerate(rows, 1):
        t = parse_time(row[tcol]) if len(row) > tcol else None
        if t is None:
            continue
        if t.get("invalid"):
            add("timeline-time-invalid", f"타임라인 {i}행", "존재하지 않는 시각·날짜·시간대")
            continue
        if t["date"] is None:
            add("timeline-date-missing", f"타임라인 {i}행")
        times.append((i, t))
        if len(row) > ecol and row[ecol].strip().lower() in EMPTY:
            add("timeline-no-evidence", f"타임라인 {i}행")
    zones = {t["tz"] for _, t in times if t["tz"]}
    if len(zones) > 1 or (zones and any(t["tz"] is None for _, t in times)):
        add("timeline-tz-mixed", "타임라인", "표기된 시간대가 일정하지 않다")
    complete = bool(times) and all(t["date"] for _, t in times) and not any(f_["code"] == "timeline-time-invalid" for f_ in f)
    if complete:
        prev = None
        for i, t in times:
            cur = to_dt(t)
            if prev and cur < prev[1]:
                add("timeline-order", f"타임라인 {i}행", f"{prev[0]}행보다 이르다")
            prev = (i, cur)

    head = "\n".join(sec.get(1, []) + sec.get(2, []))
    for minutes, phrase in claims(head):
        if not complete:
            add("elapsed-premise-missing", "요약·영향", f"'{phrase}'를 계산할 날짜 전제가 타임라인에 없다")
            continue
        dts = [to_dt(t) for _, t in times]
        diffs = {abs((a - b).total_seconds()) / 60 for a in dts for b in dts if a != b}
        approx = "약" in phrase
        tol = max(2.0, minutes * 0.1) if approx else 1.0
        if not any(abs(d - minutes) <= tol for d in diffs):
            add("elapsed-mismatch", "요약·영향", f"'{phrase}'와 맞는 두 시각의 차가 타임라인에 없다")

    facts = [l for l in sec[4] if re.match(r"^\s*\d+\.\s", l)]
    for l in facts:
        if not re.search(r"[(（][^)）]+[)）]", l):
            num = re.match(r"^\s*(\d+)", l).group(1)
            add("fact-no-source", f"사실 {num}번")
    conf = re.search(r"신뢰도\s*[:：]\s*(\S+)", head)
    if conf and "높음" in conf.group(1) and len(facts) < 2:
        add("confidence-thin", "요약", f"확인된 사실 {len(facts)}개")

    for i, row in enumerate(table(sec.get(5, [])), 1):
        if len(row) >= 5 and "채택" in row[4] and "보류" not in row[4] and row[1].strip().lower() in EMPTY:
            add("hypothesis-no-support", f"가설 {i}행")
    for i, row in enumerate(table(sec.get(7, [])), 1):
        if len(row) >= 4 and "완료" in row[3] and row[2].strip().lower() in EMPTY:
            add("action-done-unchecked", f"조치 {i}행")
    return f, True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="RCA 보고서 내부 모순 검사")
    ap.add_argument("report", type=Path)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        text = a.report.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"읽을 수 없음(판정 못 함): {exc}", file=sys.stderr)
        return 2
    findings, supported = check(text)
    if not supported:
        print("지원하지 않는 형식(판정 못 함): '## 3.' 타임라인과 '## 4.' 확인된 사실 절이 필요하다", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps({"findings": findings, "scope": "문서 안의 일관성만 본다"}, ensure_ascii=False, indent=2))
    else:
        for x in findings:
            print(f"[{x['code']}] {x['where']} {x['note']}".rstrip())
        print(f"발견 {len(findings)}건. 통과는 문서 안의 내용이 서로 맞는다는 뜻이며 원인 판단이 옳다는 뜻이 아니다.")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
