#!/usr/bin/env python3
"""기준 구현과 이식본에 같은 입력을 넣어 처음 달라지는 사례를 찾는다. 표준 라이브러리만 쓴다.

사용:
  python parity_run.py --cases cases.json --ref "python old.py" --target "node new.js" [--json]

cases.json: [{"id": "빈 입력", "args": ["--limit", "0"], "stdin": "", "env": {"TZ": "UTC"}}, ...]
  id는 필수이고 중복할 수 없다. args, stdin, env는 선택이다.

양쪽 명령은 셸 없이 `명령 + args`로 실행한다(윈도에서는 역슬래시 경로를 그대로 둔다). 비교 대상은 종료 코드, stdout, stderr이며
줄 끝 공백과 CRLF는 같게 본다(`--ignore-stderr`로 stderr 제외). 사례마다 기준을 `--repeat`회 실행해
기준 자체가 실행마다 달라지면 `비결정`으로 표시하고 비교하지 않는다(그런 호출은 응답을 고정해 넣는다).

종료 코드: 0 모든 사례가 같음, 1 다름·비결정·실행 오류가 있음, 2 입력 오류.
같음은 넣은 사례 안에서만 말한다. 사례에 없는 동작이 같다는 뜻이 아니다.
"""
from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

SAME, DIFF, NONDET, ERROR = "같음", "다름", "비결정", "실행 오류"
SNIP = 160


def split_command(text: str, windows: bool | None = None) -> list[str]:
    """명령 문자열을 나눈다. 윈도에서는 역슬래시 경로를 그대로 두고 따옴표만 벗긴다."""
    import os

    if windows is None:
        windows = os.name == "nt"
    if not windows:
        return shlex.split(text, posix=True)
    parts = shlex.split(text, posix=False)
    return [p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]


def load_cases(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"사례 파일을 읽지 못했다: {exc}") from exc
    if not isinstance(data, list) or not data:
        raise ValueError("사례 파일은 비어 있지 않은 JSON 배열이어야 한다")
    seen: set[str] = set()
    for index, case in enumerate(data):
        if not isinstance(case, dict) or not isinstance(case.get("id"), str) or not case["id"]:
            raise ValueError(f"{index + 1}번째 사례에 문자열 id가 없다")
        if case["id"] in seen:
            raise ValueError(f"id가 중복됐다: {case['id']}")
        seen.add(case["id"])
        args = case.get("args", [])
        if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
            raise ValueError(f"{case['id']}: args는 문자열 배열이어야 한다")
        if not isinstance(case.get("stdin", ""), str):
            raise ValueError(f"{case['id']}: stdin은 문자열이어야 한다")
        env = case.get("env", {})
        if not isinstance(env, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in env.items()):
            raise ValueError(f"{case['id']}: env는 문자열 사전이어야 한다")
    return data


def normalize(text: str) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(line.rstrip() for line in lines).rstrip("\n")


def run_once(command: list[str], case: dict, timeout: float, cwd: str | None) -> dict:
    import os

    env = dict(os.environ)
    env.update(case.get("env", {}))
    try:
        done = subprocess.run(
            command + case.get("args", []),
            input=case.get("stdin", ""),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            cwd=cwd,
            env=env,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return {"error": f"{timeout}초 안에 끝나지 않음"}
    except OSError as exc:
        return {"error": f"실행하지 못함: {exc}"}
    return {"code": done.returncode, "stdout": normalize(done.stdout), "stderr": normalize(done.stderr)}


def first_difference(a: str, b: str) -> dict:
    la, lb = a.split("\n"), b.split("\n")
    for index in range(max(len(la), len(lb))):
        left = la[index] if index < len(la) else "<끝>"
        right = lb[index] if index < len(lb) else "<끝>"
        if left != right:
            return {"line": index + 1, "ref": left[:SNIP], "target": right[:SNIP]}
    return {}


def judge(case: dict, ref_cmd, target_cmd, args) -> dict:
    row = {"id": case["id"]}
    reference = [run_once(ref_cmd, case, args.timeout, args.ref_cwd) for _ in range(args.repeat)]
    if any("error" in r for r in reference):
        row.update(status=ERROR, side="기준", detail=next(r["error"] for r in reference if "error" in r))
        return row
    if any(r != reference[0] for r in reference[1:]):
        row.update(status=NONDET, detail="기준이 같은 입력에 다른 결과를 냄. 응답을 고정해 넣고 다시 비교한다")
        return row
    target = run_once(target_cmd, case, args.timeout, args.target_cwd)
    if "error" in target:
        row.update(status=ERROR, side="이식본", detail=target["error"])
        return row
    ref = reference[0]
    diffs = []
    if ref["code"] != target["code"]:
        diffs.append({"field": "종료 코드", "ref": ref["code"], "target": target["code"]})
    if ref["stdout"] != target["stdout"]:
        diffs.append({"field": "stdout", **first_difference(ref["stdout"], target["stdout"])})
    if not args.ignore_stderr and ref["stderr"] != target["stderr"]:
        diffs.append({"field": "stderr", **first_difference(ref["stderr"], target["stderr"])})
    row.update(status=DIFF if diffs else SAME, differences=diffs)
    return row


def build_report(cases: list[dict], ref_cmd: list[str], target_cmd: list[str], args) -> dict:
    rows = [judge(case, ref_cmd, target_cmd, args) for case in cases]
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in (SAME, DIFF, NONDET, ERROR)}
    first = next((r["id"] for r in rows if r["status"] != SAME), None)
    return {"total": len(rows), "counts": counts, "first_not_same": first, "cases": rows,
            "scope": "넣은 사례 안에서만 같음. 사례 밖 동작은 확인하지 않음"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="기준·이식본 대조 실행")
    parser.add_argument("--cases", required=True, type=Path)
    parser.add_argument("--ref", required=True, help="기준 구현 실행 명령")
    parser.add_argument("--target", required=True, help="이식본 실행 명령")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--repeat", type=int, default=2, help="기준을 사례마다 실행할 횟수(비결정 확인, 최소 1)")
    parser.add_argument("--ignore-stderr", action="store_true")
    parser.add_argument("--ref-cwd")
    parser.add_argument("--target-cwd")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.repeat < 1 or args.timeout <= 0:
            raise ValueError("--repeat는 1 이상, --timeout은 0보다 커야 한다")
        ref_cmd, target_cmd = split_command(args.ref), split_command(args.target)
        if not ref_cmd or not target_cmd:
            raise ValueError("--ref와 --target은 비어 있을 수 없다")
        cases = load_cases(args.cases)
    except ValueError as exc:
        print(f"입력 오류: {exc}", file=sys.stderr)
        return 2
    report = build_report(cases, ref_cmd, target_cmd, args)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        c = report["counts"]
        print(f"사례 {report['total']}건: 같음 {c[SAME]}, 다름 {c[DIFF]}, 비결정 {c[NONDET]}, 실행 오류 {c[ERROR]}")
        for row in report["cases"]:
            if row["status"] == SAME:
                continue
            print(f"- [{row['status']}] {row['id']}")
            for d in row.get("differences", []):
                where = f" {d['line']}번째 줄" if "line" in d else ""
                print(f"    {d['field']}{where}: 기준={d['ref']!r} 이식본={d['target']!r}")
            if "detail" in row:
                print(f"    {row.get('side', '')} {row['detail']}".rstrip())
        print(report["scope"])
    return 0 if report["counts"][SAME] == report["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
