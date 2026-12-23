#!/usr/bin/env python3
"""M-2 채점기: 모델 산출물 묶음(zip)에 숨은 시험을 넣어 돌리고 최소 판정 JSON만 낸다.

이 파일은 채점 위치(실행 PC와 다른 장비의 별도 비관리자 계정)에서 **단독으로** 돈다. 이 저장소의 다른
모듈을 가져오지 않고 표준 라이브러리만 쓴다. docs/M2-PLAN.md 3절·결정 2.

Python 하한은 **채점 장비의 `python3` 기준 3.9**다(저장소 도구의 3.11 하한과 다르다. 채점 장비가 RHEL 9 계열이어도
돈다). 3.9.25·3.11.18·3.12.16에서 시험을 돌려 확인했고, 3.9에서 쓸 수 없는 문법·표준 라이브러리 기능을 쓰지 않는다.
실제 채점 장비의 버전은 이 저장소가 모른다: `python3 --version`으로 확인한다(docs/VERIFICATION.md).

사용:
  python m2_grade.py --bundle 산출물.zip --case-dir 숨은시험루트/사례ID --case-id 사례ID --arm skill|none \\
                     --repeat N [--timeout 초] [--out 판정.json]

숨은 사례 폴더 구성(채점 위치에만 있다):
  manifest.json   {"fail_to_pass": [시험 id, ...], "pass_to_pass": [시험 id, ...]}
  tests/          숨은 시험 파일(test*.py). 채점 때 산출물 안의 hidden_tests/ 패키지로 복사된다.

판정 JSON은 아래 다섯 필드만 담는다. 시험 이름, assert 메시지, traceback, 합계, 시간, 해시는 넣지 않는다.
  {"case_id", "arm", "repeat", "f2p_passed", "p2p_passed", "status"}
status: PASS(숨은 시험 전부 통과) / FAIL / ERROR(채점기·입력 문제로 판정하지 못함) / TIMEOUT.
어떤 실패 경로에서도 표준 출력·표준 오류에 시험 내용을 내지 않는다. 판정이 나오면 종료 코드 0, 인자 오류는 2.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

CASE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
ARMS = ("skill", "none")
STATUSES = ("PASS", "FAIL", "ERROR", "TIMEOUT")
VERDICT_KEYS = ("case_id", "arm", "repeat", "f2p_passed", "p2p_passed", "status")
MAX_FILES = 500
MAX_TOTAL_BYTES = 20 * 1024 * 1024
MAX_COUNT = 1000
DEFAULT_TIMEOUT = 300
MAX_TIMEOUT = 3600

# 시험 실행기. 산출물 코드를 가져오기 전에 시작 표지를 만든다. 표지가 없으면 채점기·환경 문제(ERROR),
# 표지가 있는데 결과가 없으면 산출물이 시험 프로세스를 죽인 것(FAIL)으로 구분한다.
RUNNER = r'''
import io, json, sys, unittest
work, marker, result_path = sys.argv[1], sys.argv[2], sys.argv[3]
open(marker, "w").close()
sys.path.insert(0, work)
passed = []
class Result(unittest.TextTestResult):
    def addSuccess(self, test):
        super().addSuccess(test)
        passed.append(test.id())
suite = unittest.defaultTestLoader.discover(work + "/hidden_tests", top_level_dir=work)
unittest.TextTestRunner(stream=io.StringIO(), resultclass=Result, verbosity=0).run(suite)
tmp = result_path + ".tmp"
with open(tmp, "w", encoding="utf-8") as stream:
    json.dump(passed, stream)
import os
os.replace(tmp, result_path)
'''


def validate_verdict(verdict):
    """판정 JSON이 최소 스키마인지 확인한다. 어긋나면 ValueError(내용은 담지 않는다)."""
    if type(verdict) is not dict or set(verdict) != set(VERDICT_KEYS):
        raise ValueError("bad verdict shape")
    if type(verdict["case_id"]) is not str or not CASE_ID_RE.fullmatch(verdict["case_id"]):
        raise ValueError("bad case id")
    if verdict["arm"] not in ARMS:
        raise ValueError("bad arm")
    for key, low, high in (("repeat", 1, 20), ("f2p_passed", 0, MAX_COUNT), ("p2p_passed", 0, MAX_COUNT)):
        value = verdict[key]
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"bad {key}")
    if verdict["status"] not in STATUSES:
        raise ValueError("bad status")
    return verdict


def _safe_member(name):
    if not name or name.startswith("/") or "\\" in name or ":" in name or "\x00" in name:
        return False
    parts = name.split("/")
    return all(part not in ("", ".", "..") for part in parts)


def extract_bundle(bundle, dest):
    """산출물 zip을 풀어 dest에 쓴다. 경로 이탈·링크·과대 크기는 거부한다(산출물은 신뢰하지 않는다)."""
    dest = Path(dest).resolve()
    total = 0
    with zipfile.ZipFile(bundle) as archive:
        infos = archive.infolist()
        if len(infos) > MAX_FILES:
            raise ValueError("too many entries")
        for info in infos:
            if info.is_dir():
                continue
            if not _safe_member(info.filename):
                raise ValueError("unsafe path")
            if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                raise ValueError("link entry")
            target = (dest / info.filename).resolve()
            if not target.is_relative_to(dest):
                raise ValueError("path escape")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, open(target, "xb") as output:
                while True:
                    chunk = source.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_TOTAL_BYTES:
                        raise ValueError("too large")
                    output.write(chunk)


def _load_manifest(case_dir):
    data = json.loads((Path(case_dir) / "manifest.json").read_text(encoding="utf-8"))
    if type(data) is not dict or set(data) != {"fail_to_pass", "pass_to_pass"}:
        raise ValueError("bad manifest")
    lists = {}
    for key in ("fail_to_pass", "pass_to_pass"):
        ids = data[key]
        if type(ids) is not list or not 1 <= len(ids) <= MAX_COUNT or not all(type(i) is str and i for i in ids):
            raise ValueError("bad manifest")
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate id")
        lists[key] = ids
    if set(lists["fail_to_pass"]) & set(lists["pass_to_pass"]):
        raise ValueError("overlapping ids")
    return lists


def _run_quiet(command, cwd, timeout):
    """출력을 버리고 실행한다. 시간 초과면 프로세스 그룹을 끝내고 'TIMEOUT', 끝나면 'DONE'."""
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1", "HOME": str(cwd), "TMPDIR": str(cwd)}
    for name in ("SYSTEMROOT", "SystemRoot", "TEMP", "TMP"):
        if name in os.environ:
            env[name] = os.environ[name]
    options = {"cwd": str(cwd), "env": env, "stdin": subprocess.DEVNULL,
               "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "posix":
        options["start_new_session"] = True
    process = subprocess.Popen(command, **options)
    try:
        try:
            process.wait(timeout=timeout)
            return "DONE"
        except subprocess.TimeoutExpired:
            return "TIMEOUT"
    finally:
        if os.name == "posix":
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        if process.poll() is None:
            process.kill()
        process.wait()


def grade(bundle, case_dir, timeout=DEFAULT_TIMEOUT):
    """(status, f2p_passed, p2p_passed). 어떤 예외도 'ERROR', 0, 0으로 접는다."""
    work = runner_dir = None
    try:
        lists = _load_manifest(case_dir)
        tests = Path(case_dir) / "tests"
        if not tests.is_dir() or not any(tests.glob("test*.py")):
            return "ERROR", 0, 0
        work = Path(tempfile.mkdtemp(prefix="m2-work-"))
        runner_dir = Path(tempfile.mkdtemp(prefix="m2-runner-"))
        extract_bundle(bundle, work)
        shutil.rmtree(work / "hidden_tests", ignore_errors=True)
        shutil.copytree(tests, work / "hidden_tests", ignore=shutil.ignore_patterns("__pycache__"))
        (work / "hidden_tests" / "__init__.py").write_text("", encoding="utf-8")
        runner = runner_dir / "runner.py"
        runner.write_text(RUNNER, encoding="utf-8")
        marker, result_path = runner_dir / "started", runner_dir / "result.json"
        outcome = _run_quiet([sys.executable, "-I", str(runner), str(work), str(marker), str(result_path)], work, timeout)
        if outcome == "TIMEOUT":
            return "TIMEOUT", 0, 0
        if not marker.exists():
            return "ERROR", 0, 0
        if not result_path.exists():
            return "FAIL", 0, 0  # 산출물이 시험 프로세스를 죽였다
        passed = set(json.loads(result_path.read_text(encoding="utf-8")))
        f2p = sum(1 for i in lists["fail_to_pass"] if i in passed)
        p2p = sum(1 for i in lists["pass_to_pass"] if i in passed)
        everything = f2p == len(lists["fail_to_pass"]) and p2p == len(lists["pass_to_pass"])
        return ("PASS" if everything else "FAIL"), f2p, p2p
    except Exception:
        return "ERROR", 0, 0
    finally:
        for folder in (work, runner_dir):
            if folder is not None:
                shutil.rmtree(folder, ignore_errors=True)


def build_verdict(case_id, arm, repeat, bundle, case_dir, timeout=DEFAULT_TIMEOUT):
    status, f2p, p2p = grade(bundle, case_dir, timeout)
    return validate_verdict({"case_id": case_id, "arm": arm, "repeat": repeat,
                             "f2p_passed": f2p, "p2p_passed": p2p, "status": status})


def _parse(argv):
    names = {"--bundle", "--case-dir", "--case-id", "--arm", "--repeat", "--timeout", "--out"}
    values = {}
    items = list(argv)
    while items:
        name = items.pop(0)
        if name not in names or not items or name in values:
            return None
        values[name] = items.pop(0)
    if not {"--bundle", "--case-dir", "--case-id", "--arm", "--repeat"} <= set(values):
        return None
    return values


def main(argv=None):
    values = _parse(sys.argv[1:] if argv is None else argv)
    try:
        if values is None:
            raise ValueError("usage")
        timeout = int(values.get("--timeout", DEFAULT_TIMEOUT))
        if not 1 <= timeout <= MAX_TIMEOUT:
            raise ValueError("usage")
        shape = {"case_id": values["--case-id"], "arm": values["--arm"], "repeat": int(values["--repeat"]),
                 "f2p_passed": 0, "p2p_passed": 0, "status": "ERROR"}
        validate_verdict(shape)
    except (ValueError, TypeError):
        print("입력 오류", file=sys.stderr)
        return 2
    verdict = build_verdict(shape["case_id"], shape["arm"], shape["repeat"],
                            values["--bundle"], values["--case-dir"], timeout)
    text = json.dumps(verdict, sort_keys=True, ensure_ascii=True)
    if "--out" in values:
        try:
            with open(values["--out"], "x", encoding="utf-8") as stream:
                stream.write(text + "\n")
        except OSError:
            print("출력 오류", file=sys.stderr)
            return 2
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
