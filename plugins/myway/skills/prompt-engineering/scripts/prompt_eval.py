#!/usr/bin/env python3
"""프롬프트를 사례 파일로 반복 실행하고 사례별 통과율을 낸다. 표준 라이브러리만 쓴다.

사용:
  python prompt_eval.py --prompt prompt.txt --cases cases.json --runner "claude -p --model haiku" [--repeat 3] [--json]
  python prompt_eval.py ... --compare 이전_보고서.json     # 사례별 통과율 변화를 함께 낸다

prompt.txt: 평가할 프롬프트. `{{INPUT}}`이 있으면 입력으로 바꾸고, 없으면 끝에 빈 줄을 두고 붙인다.
--runner: 완성된 프롬프트를 표준 입력으로 받아 답을 표준 출력에 내는 명령(셸 없이 실행). 모델 호출 방식은 사용자가 정한다.
cases.json: [{"id": "...", "input": "...", "expect": {...}}]. expect 키(모두 만족해야 통과):
  json_equals   답 전체가 이 JSON과 같음(코드펜스·설명이 붙으면 실패)
  json_keys     답 전체가 JSON 객체이고 키 집합이 정확히 같음
  regex / not_regex   답에 이 패턴이 있음 / 없음
  contains / not_contains   문자열 목록이 모두 있음 / 하나도 없음
  max_chars     답 길이 상한
종료 코드: 0 모든 사례가 모든 반복에서 통과, 1 실패 또는 불안정(같은 사례가 반복마다 다름)·실행 오류 있음, 2 입력 오류.
통과는 적은 기준을 만족했다는 뜻이며 의미 품질이나 사례 밖 입력에서의 동작을 보증하지 않는다.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

EXPECT_KEYS = {"json_equals", "json_keys", "regex", "not_regex", "contains", "not_contains", "max_chars"}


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
        if not isinstance(case.get("input"), str):
            raise ValueError(f"{case['id']}: input은 문자열이어야 한다")
        expect = case.get("expect")
        if not isinstance(expect, dict) or not expect:
            raise ValueError(f"{case['id']}: expect가 비어 있다(기준 없는 사례는 통과를 보증하지 못한다)")
        unknown = set(expect) - EXPECT_KEYS
        if unknown:
            raise ValueError(f"{case['id']}: 알 수 없는 expect 키 {sorted(unknown)}")
        for key in ("regex", "not_regex"):
            if key in expect:
                try:
                    re.compile(expect[key])
                except (re.error, TypeError) as exc:
                    raise ValueError(f"{case['id']}: {key}가 올바른 정규식이 아니다: {exc}") from exc
        for key in ("contains", "not_contains"):
            if key in expect and not (isinstance(expect[key], list) and all(isinstance(x, str) for x in expect[key])):
                raise ValueError(f"{case['id']}: {key}는 문자열 배열이어야 한다")
        if "max_chars" in expect and not (isinstance(expect["max_chars"], int) and not isinstance(expect["max_chars"], bool)):
            raise ValueError(f"{case['id']}: max_chars는 정수여야 한다")
    return data


def build_prompt(template: str, user_input: str) -> str:
    if "{{INPUT}}" in template:
        return template.replace("{{INPUT}}", user_input)
    return template.rstrip("\n") + "\n\n" + user_input


def check(answer: str, expect: dict) -> list[str]:
    """실패한 기준 이름 목록. 비어 있으면 통과."""
    failed = []
    text = answer.strip()
    if "json_equals" in expect or "json_keys" in expect:
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
            failed.append("json_parse")
        if parsed is not None or "json_parse" not in failed:
            if "json_equals" in expect and parsed != expect["json_equals"]:
                failed.append("json_equals")
            if "json_keys" in expect and not (isinstance(parsed, dict) and set(parsed) == set(expect["json_keys"])):
                failed.append("json_keys")
    if "regex" in expect and not re.search(expect["regex"], answer):
        failed.append("regex")
    if "not_regex" in expect and re.search(expect["not_regex"], answer):
        failed.append("not_regex")
    if any(s not in answer for s in expect.get("contains", [])):
        failed.append("contains")
    if any(s in answer for s in expect.get("not_contains", [])):
        failed.append("not_contains")
    if "max_chars" in expect and len(answer) > expect["max_chars"]:
        failed.append("max_chars")
    return failed


def run_runner(command: list[str], prompt: str, timeout: float) -> dict:
    try:
        done = subprocess.run(command, input=prompt, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, shell=False)
    except subprocess.TimeoutExpired:
        return {"error": f"{timeout}초 안에 끝나지 않음"}
    except OSError as exc:
        return {"error": f"실행하지 못함: {exc}"}
    if done.returncode != 0:
        return {"error": f"종료 코드 {done.returncode}: {done.stderr.strip()[:120]}"}
    return {"answer": done.stdout}


def evaluate(template: str, cases: list[dict], command: list[str], repeat: int, timeout: float) -> dict:
    rows = []
    for case in cases:
        prompt = build_prompt(template, case["input"])
        runs = []
        for _ in range(repeat):
            result = run_runner(command, prompt, timeout)
            if "error" in result:
                runs.append({"status": "실행 오류", "detail": result["error"]})
                continue
            failed = check(result["answer"], case["expect"])
            runs.append({"status": "통과" if not failed else "실패", "failed": failed,
                         "answer": result["answer"][:200] if failed else ""})
        passed = sum(1 for r in runs if r["status"] == "통과")
        errors = sum(1 for r in runs if r["status"] == "실행 오류")
        rows.append({"id": case["id"], "passed": passed, "repeat": repeat, "errors": errors,
                     "unstable": 0 < passed < repeat, "runs": runs})
    total = sum(r["repeat"] for r in rows)
    return {"cases": rows, "pass_rate": round(sum(r["passed"] for r in rows) / total, 4),
            "scope": "넣은 사례와 적은 기준 안에서만의 통과율이다"}


def main(argv: list[str] | None = None) -> int:
    import shlex

    parser = argparse.ArgumentParser(description="프롬프트 반복 평가")
    parser.add_argument("--prompt", required=True, type=Path)
    parser.add_argument("--cases", required=True, type=Path)
    parser.add_argument("--runner", required=True)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--compare", type=Path, help="이전 보고서(JSON)와 사례별 통과율 비교")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.repeat < 1 or args.timeout <= 0:
            raise ValueError("--repeat는 1 이상, --timeout은 0보다 커야 한다")
        template = args.prompt.read_text(encoding="utf-8")
        if not template.strip():
            raise ValueError("프롬프트 파일이 비어 있다")
        cases = load_cases(args.cases)
        command = shlex.split(args.runner, posix=sys.platform != "win32")
        if sys.platform == "win32":
            command = [c[1:-1] if len(c) > 1 and c[0] == c[-1] and c[0] in "\"'" else c for c in command]
        if not command:
            raise ValueError("--runner가 비어 있다")
        previous = json.loads(args.compare.read_text(encoding="utf-8")) if args.compare else None
    except (ValueError, OSError) as exc:
        print(f"입력 오류: {exc}", file=sys.stderr)
        return 2
    report = evaluate(template, cases, command, args.repeat, args.timeout)
    if previous:
        old = {c["id"]: c for c in previous.get("cases", [])}
        for row in report["cases"]:
            if row["id"] in old:
                row["before"] = f"{old[row['id']]['passed']}/{old[row['id']]['repeat']}"
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for row in report["cases"]:
            mark = "불안정" if row["unstable"] else ("통과" if row["passed"] == row["repeat"] else "실패")
            before = f" (이전 {row['before']})" if "before" in row else ""
            print(f"[{mark}] {row['id']}: {row['passed']}/{row['repeat']}{before}" + (f" 오류 {row['errors']}" if row["errors"] else ""))
            for run in row["runs"]:
                if run["status"] == "실패":
                    print(f"    실패 기준 {run['failed']}: {run['answer']!r}")
                    break
                if run["status"] == "실행 오류":
                    print(f"    {run['detail']}")
                    break
        print(f"전체 통과율 {report['pass_rate']:.0%}. {report['scope']}")
    ok = all(r["passed"] == r["repeat"] for r in report["cases"])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
