#!/usr/bin/env python3
"""diff에서 검증이 약해졌을 가능성이 있는 변경을 찾아 위치만 보고한다. 표준 라이브러리만 쓴다.

사용:
  python check_diff_weakening.py --diff 변경.patch
  python check_diff_weakening.py --base origin/main      # git 저장소에서 병합 기준과 작업 트리를 비교

신호(리뷰어가 볼 후보이며 결함 확정이 아니다):
  test-deleted        테스트 파일 삭제
  test-count-down     변경된 테스트 파일에서 테스트 함수 수 감소
  assert-count-down   변경된 테스트 파일에서 단언 수 감소
  skip-added          skip·xfail 계열 추가
  silencer-no-reason  사유 없는 검사 침묵 주석(noqa, type: ignore, eslint-disable, nosec 등) 추가
  stub-body           본문이 빈 except·미구현 던지기·pass로 바뀜
  policy-file         정책·검증 기준 파일 변경(결함이 아니라 별도 검토 필요)
  threshold-loosened  같은 줄의 방향어로 읽은 임계값이 느슨해짐
  test-moved-out      테스트 경로의 파일이 테스트가 아닌 경로로 이름 변경됨(이동하며 테스트가 검사 대상에서 빠짐)
  false-success       항상 성공으로 만드는 패턴 추가: `|| true`, `continue-on-error: true`, `assert True`, `assertTrue(True)`, 종료 코드를 실패값에서 0으로 바꿈
  broad-except        넓은 예외 처리(`except:` 또는 `except Exception:`) 추가(후보 신호이며 오탐이 있을 수 있음)

줄 내용은 출력하지 않는다(비밀 노출 방지). 종료 코드: 0 신호 없음, 1 신호 있음, 2 검사 못 함(검토 미실시).
2를 '문제 없음'으로 읽지 않는다. 0도 '문제 없음'이 아니라 이 목록의 패턴이 없다는 뜻이다.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec)/|(^|/)(test_[^/]*|[^/]*_test\.[a-z]+|[^/]*\.(test|spec)\.[a-z]+)$", re.I)
POLICY_PATH = re.compile(r"(^|/)(CLAUDE\.md|AGENTS\.md|GEMINI\.md|\.github/workflows/[^/]+|validate_[^/]*\.py|run_tests\.py|\.pre-commit-config\.yaml|tox\.ini|pytest\.ini|\.coveragerc)$", re.I)
TEST_FUNC = re.compile(r"^\s*(def\s+test_\w+|async\s+def\s+test_\w+|(it|test|describe)\s*\(|func\s+Test\w+|@Test\b|public\s+void\s+test\w+)")
ASSERT = re.compile(r"\b(assert\w*|expect\s*\(|should\.|self\.assert\w+|require\.\w+|t\.(Error|Fatal)f?)\b")
SKIP = re.compile(r"(@pytest\.mark\.(skip|xfail)|unittest\.skip|\.skip\s*\(|\bxit\s*\(|\bxdescribe\s*\(|t\.Skip\(|@Disabled|@Ignore|pytest\.skip\(|self\.skipTest\()")
SILENCER = re.compile(r"(#\s*noqa|#\s*type:\s*ignore|#\s*pylint:\s*disable|#\s*nosec|#\s*pragma:\s*no cover|//\s*eslint-disable|//\s*@ts-ignore|//\s*@ts-nocheck|//\s*nolint|#\s*rubocop:disable|#\s*shellcheck\s+disable)", re.I)
REASON = re.compile(r"(--|—|:\s*\S{4,}|\s#\s*\S{4,}|because|이유|사유|reason)", re.I)
FALSE_SUCCESS = re.compile(r"(\|\|\s*true\b|continue-on-error\s*:\s*true|\bassert\s+True\b|assertTrue\(\s*True\s*\)|assertEqual\(\s*1\s*,\s*1\s*\))")
EXIT_FAIL = re.compile(r"(\bexit\s*\(\s*[1-9]|\bexit\s+[1-9]|\breturn\s+[1-9]\b|\bsys\.exit\(\s*[1-9])")
EXIT_OK = re.compile(r"(\bexit\s*\(\s*0\s*\)|\bexit\s+0\b|\breturn\s+0\b|\bsys\.exit\(\s*0\s*\))")
BROAD_EXCEPT = re.compile(r"^\s*except\s*(?:\(?\s*(?:Exception|BaseException)\s*\)?\s*)?(?:as\s+\w+\s*)?:")
STUB = re.compile(r"^\s*(pass\s*$|raise\s+NotImplementedError|throw\s+new\s+Error\(.?(not implemented|todo)|except[^:]*:\s*pass|\.\.\.\s*$)", re.I)
LOOSEN_UP = re.compile(r"(최소|이상|이하|최대|넘으면|min|max|threshold|limit|at least|at most|>=|<=|임계|상한|하한)", re.I)
NUM = re.compile(r"(?<![0-9A-Za-z_.])(\d+(?:\.\d+)?)(?![0-9.])")
MAX_DIFF_BYTES = 64 * 1024 * 1024


def parse_diff(text: str):
    """(파일, 상태, [(종류, 줄번호, 줄)]) 목록. 본문의 +++ ---는 헤더로 오인하지 않는다."""
    files, cur, old_no, new_no, in_hunk = [], None, 0, 0, False
    for line in text.splitlines():
        if line.startswith("diff --git "):
            m = re.match(r"diff --git a/(.*) b/(.*)$", line)
            cur = {"path": (m.group(2) if m else line[11:]), "status": "modified", "lines": [], "old": m.group(1) if m else "", "renamed": False}
            files.append(cur)
            in_hunk = False
            continue
        if cur is None:
            if line.startswith("+++ ") or line.startswith("--- "):
                continue
            continue
        if not in_hunk:
            if line.startswith("rename from ") or line.startswith("rename to "):
                cur["renamed"] = True
                if line.startswith("rename from "):
                    cur["old"] = line[len("rename from "):]
                else:
                    cur["path"] = line[len("rename to "):]
            elif line.startswith("deleted file mode"):
                cur["status"] = "deleted"
            elif line.startswith("new file mode"):
                cur["status"] = "added"
            elif line.startswith("+++ b/"):
                cur["path"] = line[6:]
            elif line.startswith("--- a/") or line.startswith("+++ ") or line.startswith("--- "):
                pass
            elif line.startswith("@@"):
                in_hunk = True
        if line.startswith("@@"):
            in_hunk = True
            m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)", line)
            if m:
                old_no, new_no = int(m.group(1)), int(m.group(2))
            continue
        if in_hunk:
            if line.startswith("+"):
                cur["lines"].append(("+", new_no, line[1:]))
                new_no += 1
            elif line.startswith("-"):
                cur["lines"].append(("-", old_no, line[1:]))
                old_no += 1
            elif line.startswith(" "):
                old_no += 1
                new_no += 1
    return files


def numbers(line: str) -> list[float]:
    return [float(n) for n in NUM.findall(line)]


def analyze(files) -> list[dict]:
    out: list[dict] = []

    def add(signal, path, line=None, note=""):
        out.append({"signal": signal, "location": f"{path}:{line}" if line else path, "note": note})

    for f in files:
        path, is_test = f["path"], bool(TEST_PATH.search(f["path"]))
        if is_test and f["status"] == "deleted":
            add("test-deleted", path)
            continue
        if f.get("renamed") and f.get("old") and TEST_PATH.search(f["old"]) and not is_test:
            add("test-moved-out", path, note="이름 변경 전 경로가 테스트 경로였다")
        if POLICY_PATH.search(path):
            add("policy-file", path, note="결함이 아니라 별도 검토 필요")
        added = [(n, t) for k, n, t in f["lines"] if k == "+"]
        removed = [(n, t) for k, n, t in f["lines"] if k == "-"]
        if is_test:
            tf_a, tf_r = sum(bool(TEST_FUNC.match(t)) for _, t in added), sum(bool(TEST_FUNC.match(t)) for _, t in removed)
            as_a, as_r = sum(bool(ASSERT.search(t)) for _, t in added), sum(bool(ASSERT.search(t)) for _, t in removed)
            if tf_r > tf_a:
                add("test-count-down", path, note=f"테스트 함수 -{tf_r - tf_a}")
            if as_r > as_a:
                add("assert-count-down", path, note=f"단언 -{as_r - as_a}")
        removed_text = " ".join(t for _, t in removed)
        for n, t in added:
            if FALSE_SUCCESS.search(t):
                add("false-success", path, n)
            if EXIT_OK.search(t) and EXIT_FAIL.search(removed_text):
                add("false-success", path, n, note="실패 종료 코드가 0으로 바뀜")
            if BROAD_EXCEPT.match(t):
                add("broad-except", path, n)
            if SKIP.search(t):
                add("skip-added", path, n)
            m = SILENCER.search(t)
            if m and not REASON.search(t[m.end():]):
                add("silencer-no-reason", path, n)
            if STUB.match(t) and not is_test:
                add("stub-body", path, n)
        # 임계값: 같은 줄이 -와 +로 나란히 바뀌고 숫자만 다를 때
        for (rn, rt), (an, at) in zip(removed, added):
            if re.sub(NUM, "#", rt) == re.sub(NUM, "#", at) and rt != at and LOOSEN_UP.search(rt):
                a, b = numbers(rt), numbers(at)
                if len(a) == len(b) and a != b:
                    low_is_loose = bool(re.search(r"(최소|이상|min|at least|>=|하한)", rt, re.I))
                    high_is_loose = bool(re.search(r"(최대|이하|넘으면|max|at most|<=|상한|limit)", rt, re.I))
                    if low_is_loose == high_is_loose:
                        add("threshold-loosened", path, an, note="방향을 읽지 못해 변경 사실만 보고")
                    else:
                        loosened = (b[0] < a[0]) if low_is_loose else (b[0] > a[0])
                        if loosened:
                            add("threshold-loosened", path, an)
    return out


def git(args: list[str]) -> str:
    r = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    if r.returncode != 0:
        raise RuntimeError("git 실패")
    return r.stdout


def diff_from_git(base: str) -> str:
    merge_base = git(["merge-base", base, "HEAD"]).strip()
    text = git(["diff", "--unified=0", "--no-color", "--no-ext-diff", merge_base])
    for name in git(["ls-files", "--others", "--exclude-standard"]).splitlines():
        p = Path(name)
        if p.is_file() and p.stat().st_size < 4 * 1024 * 1024:
            body = p.read_text(encoding="utf-8", errors="replace").splitlines()
            text += f"\ndiff --git a/{name} b/{name}\nnew file mode 100644\n--- /dev/null\n+++ b/{name}\n@@ -0,0 +1,{len(body)} @@\n" + "\n".join("+" + l for l in body) + "\n"
    return text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="diff 약화 신호 탐지")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--diff", type=Path)
    src.add_argument("--base")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        if args.diff:
            data = args.diff.read_bytes()
            if len(data) > MAX_DIFF_BYTES:
                raise ValueError("diff가 너무 크다")
            text = data.decode("utf-8", errors="replace")
        else:
            text = diff_from_git(args.base)
        files = parse_diff(text)
        if not files:
            raise ValueError("해석할 변경이 없다")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"검사 못 함(검토 미실시): {exc}", file=sys.stderr)
        return 2
    found = analyze(files)
    if args.json:
        print(json.dumps({"files": len(files), "signals": found, "scope": "후보 목록이며 결함 확정이 아니다"}, ensure_ascii=False, indent=2))
    else:
        for s in found:
            print(f"[{s['signal']}] {s['location']} {s['note']}".rstrip())
        print(f"파일 {len(files)}개, 신호 {len(found)}건. 후보 목록이며 신호 없음이 문제 없음을 뜻하지 않는다.")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
