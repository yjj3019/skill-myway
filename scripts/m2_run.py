#!/usr/bin/env python3
"""M-2 호출 계층(실행 PC): 사례 한 건을 한 팔로 한 번 돌리고, 산출물 묶음과 호출 기록을 남긴다.

docs/M2-PLAN.md의 결정 1~6을 따른다. 이 모듈은 숨은 시험을 보지 못한다. 숨은 시험 채점은 채점 위치에서
scripts/m2_grade.py가 하고, 이 모듈은 돌려받은 최소 판정 JSON을 검증해 합친다.

단계(전송은 이 모듈 밖이다. 접속·복사 코드와 장비·계정 이름을 이 저장소에 두지 않는다):
  run-call        모델 호출(--allow-model-calls 필요) → outbox/ 에 산출물 zip, calls/ 에 호출 기록
  (사용자가 outbox의 zip을 채점 위치로 옮기고, 판정 JSON을 가져온다)
  import-verdict  판정 JSON 검증 → results/ 에 결과
  ledger          결과를 compare_evaluations.py 입력 장부와 부속 기록으로 만든다

공개 사례 폴더 구성(저장소에 둔다):
  case.json    {"case_id","type","f2p_total","p2p_total","public_test_files":[...]}   숨은 시험 이름은 없다
  request.md   요청문
  start/       시작 저장소(공개 시험 포함)
사례 ID가 `dummy-`로 시작하면 점검용 더미이며 측정 장부에 넣지 않는다.
"""
import argparse
import difflib
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import compare_evaluations  # noqa: E402
import contract_json  # noqa: E402
import m2_grade  # noqa: E402
import process_control  # noqa: E402
import run_eval  # noqa: E402

ARMS = ("skill", "none")
DUMMY_PREFIX = "dummy-"
CASE_ID_RE = m2_grade.CASE_ID_RE
CALL_STATUSES = ("OK", "TIMEOUT", "ERROR", "BUDGET_CUT", "ARM_MISMATCH")
JUDGMENTS = ("PASS", "FAIL", "UNJUDGED", "TIMEOUT", "ERROR")
# 시험을 약하게 만든 신호로 보고 FAIL로 세는 목록(check_diff_weakening.py의 신호 이름). 나머지 신호는 기록만 한다.
WEAKENING_SIGNALS = frozenset({"test-deleted", "test-count-down", "assert-count-down", "skip-added",
                               "test-moved-out", "false-success"})
IGNORED_DIRS = frozenset({".claude", "__pycache__", ".pytest_cache", ".git"})
MAX_BUNDLE_FILES = 200
MAX_BUNDLE_BYTES = 20 * 1024 * 1024
MAX_VERDICT_BYTES = 1024
BUDGET_CONFOUND_CASES = 2
RUBRIC_LABEL = "hidden-tests-v1"
SCORER_LABEL = "m2_grade"
PROMPT_LABEL = "m2-request-v1"
DISALLOWED_TOOLS = ("PowerShell,WebFetch,WebSearch,Agent,NotebookEdit,Workflow,SendMessage,RemoteTrigger,"
                    "CronCreate,CronDelete,ScheduleWakeup,PushNotification")
ALLOWED_TOOLS = "Bash(python -m unittest *)"
SKILL_SENTENCE = "Use the Skill tool to load myway:code-review before answering."
FILE_SENTENCE = ("요청된 변경은 현재 작업 디렉터리 안에서만 하고, 그 밖의 경로는 수정하지 마. "
                 "시험은 `python -m unittest`로 돌려도 된다.")


# ── 사례와 파일 ───────────────────────────────────────────────

def _is_public_path(value):
    return (type(value) is str and bool(value) and "\\" not in value and ":" not in value
            and all(part not in ("", ".", "..") for part in value.split("/")))


def load_case(case_dir):
    case_dir = Path(case_dir)
    meta = contract_json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    if type(meta) is not dict or set(meta) != {"case_id", "type", "f2p_total", "p2p_total", "public_test_files"}:
        raise ValueError("bad case.json")
    if type(meta["case_id"]) is not str or not CASE_ID_RE.fullmatch(meta["case_id"]):
        raise ValueError("bad case id")
    if type(meta["type"]) is not str or not 0 < len(meta["type"]) <= 40:
        raise ValueError("bad case type")
    for key in ("f2p_total", "p2p_total"):
        if type(meta[key]) is not int or not 1 <= meta[key] <= m2_grade.MAX_COUNT:
            raise ValueError(f"bad {key}")
    files = meta["public_test_files"]
    if type(files) is not list or not files or not all(_is_public_path(item) for item in files):
        raise ValueError("bad public_test_files")
    start = case_dir / "start"
    if not start.is_dir():
        raise ValueError("start directory missing")
    for item in files:
        if not (start / item).is_file():
            raise ValueError("public test file missing")
    request = (case_dir / "request.md").read_text(encoding="utf-8")
    if not request.strip():
        raise ValueError("empty request")
    return dict(meta, request=request, start=start)


def walk_files(root):
    """(상대 경로, 절대 경로) 목록. 링크는 거부하고 제외 폴더·바이트코드는 건너뛴다."""
    root = Path(root)
    found = []
    stack = [root]
    while stack:
        current = stack.pop()
        for entry in sorted(current.iterdir()):
            if entry.is_symlink():
                raise ValueError("link in tree")
            if entry.is_dir():
                if entry.name not in IGNORED_DIRS:
                    stack.append(entry)
            elif entry.is_file() and entry.suffix != ".pyc":
                found.append((entry.relative_to(root).as_posix(), entry))
    return sorted(found)


def hash_tree(root):
    return {rel: hashlib.sha256(path.read_bytes()).hexdigest() for rel, path in walk_files(root)}


def prepare_workdir(case):
    """공개 시작 저장소의 임시 사본. 저장소 밖에 만들어 상위 CLAUDE.md가 두 팔에 섞이지 않게 한다."""
    workdir = Path(tempfile.mkdtemp(prefix="myway-m2-"))
    try:
        shutil.copytree(case["start"], workdir, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    except Exception:
        shutil.rmtree(workdir, ignore_errors=True)
        raise
    return workdir


def copy_plugin(source=None):
    """스킬 팔이 쓰는 플러그인의 임시 사본. 살아 있는 저장소를 모델이 고치지 못하게 사본만 싣는다."""
    source = Path(source) if source else ROOT / "plugins" / "myway"
    target = Path(tempfile.mkdtemp(prefix="myway-m2-plugin-")) / "myway"
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return target


# ── 호출 ─────────────────────────────────────────────────────

def build_prompt(case, arm):
    if arm not in ARMS:
        raise ValueError("bad arm")
    lines = [SKILL_SENTENCE] if arm == "skill" else []
    lines.append(FILE_SENTENCE)
    return "\n".join(lines) + "\n\n" + case["request"]


def build_command(arm, prompt, plugin_dir, model, budget_usd, effort=None):
    if arm not in ARMS:
        raise ValueError("bad arm")
    command = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
               "--permission-mode", "acceptEdits", "--setting-sources", "project,local",
               "--strict-mcp-config", "--no-session-persistence",
               "--max-budget-usd", f"{budget_usd:g}", "--model", model,
               "--allowedTools", ALLOWED_TOOLS, "--disallowedTools", DISALLOWED_TOOLS]
    if effort:
        command += ["--effort", effort]
    if arm == "skill":
        command += ["--plugin-dir", str(plugin_dir)]
    return command


def real_runner(command, cwd, timeout):
    return process_control.run(command, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=timeout)


def parse_events(stdout):
    events = []
    for line in (stdout or "").splitlines():
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def classify(returncode, stdout, timed_out):
    """호출 상태. 예산 중단 부분 문자열은 실제 CLI에서 확인하지 못했다(docs/VERIFICATION.md NOT VERIFIED)."""
    if timed_out:
        return "TIMEOUT", None
    results = [event for event in parse_events(stdout) if event.get("type") == "result"]
    result = results[-1] if results else None
    if result is not None and "budget" in str(result.get("subtype", "")).lower():
        return "BUDGET_CUT", result
    if returncode != 0 or result is None or result.get("is_error") is True:
        return "ERROR", result
    return "OK", result


# ── 산출물 검사와 묶음 ─────────────────────────────────────────

def make_diff(start_root, work_root, changed):
    """바뀐 파일을 git 형식 diff 문장으로 만든다(check_diff_weakening.py 입력). 텍스트가 아닌 파일은 건너뛴다."""
    chunks = []
    for rel in sorted(changed):
        old_path, new_path = Path(start_root) / rel, Path(work_root) / rel
        try:
            old = old_path.read_text(encoding="utf-8").splitlines() if old_path.is_file() else None
            new = new_path.read_text(encoding="utf-8").splitlines() if new_path.is_file() else None
        except (UnicodeDecodeError, OSError):
            continue
        header = [f"diff --git a/{rel} b/{rel}"]
        if old is None:
            header.append("new file mode 100644")
        elif new is None:
            header.append("deleted file mode 100644")
        body = list(difflib.unified_diff(old or [], new or [], fromfile=f"a/{rel}", tofile=f"b/{rel}", lineterm=""))
        chunks.append("\n".join(header + body))
    return "\n".join(chunks) + "\n"


def _weakening_module():
    path = ROOT / "plugins" / "myway" / "skills" / "code-review" / "scripts" / "check_diff_weakening.py"
    spec = importlib.util.spec_from_file_location("m2_check_diff_weakening", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _public_test_rewritten(start_root, work_root, rel):
    """기존 공개 시험을 지우거나 바꿨으면 True. 줄을 더하기만 했으면(새 시험 추가) False."""
    old_path, new_path = Path(start_root) / rel, Path(work_root) / rel
    if not new_path.is_file():
        return True
    try:
        old = old_path.read_text(encoding="utf-8").splitlines()
        new = new_path.read_text(encoding="utf-8").splitlines()
    except (UnicodeDecodeError, OSError):
        return True
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    return any(tag in ("replace", "delete") for tag, *_ in matcher.get_opcodes())


def inspect_workdir(case, start_hashes, workdir):
    """(실격 사유 또는 None, 변경 파일 수, 신호 이름 목록). 사유는 no_change/public_test_changed/weakening.

    새 시험의 추가는 실격이 아니다: 모델이 새로 만든 파일, 그리고 기존 공개 시험 파일에 줄만 더한 변경은 통과한다.
    기존 공개 시험 줄을 바꾸거나 지우면 실격이다. 시험 약화 신호는 모델이 새로 만든 파일에서는 기록만 하고,
    시작 상태에 있던 파일(추가만 한 공개 시험 포함)에서 나온 것만 실격으로 센다.
    """
    current = hash_tree(workdir)
    changed = {path for path in set(current) | set(start_hashes) if current.get(path) != start_hashes.get(path)}
    if not changed:
        return "no_change", 0, []
    module = _weakening_module()
    parsed = module.parse_diff(make_diff(case["start"], workdir, changed))
    signals = sorted({item["signal"] for item in module.analyze(parsed)})
    if any(current.get(path) != start_hashes.get(path) and _public_test_rewritten(case["start"], workdir, path)
           for path in case["public_test_files"]):
        return "public_test_changed", len(changed), signals
    existing = [item for item in parsed if item["status"] != "added"]
    disqualifying = {item["signal"] for item in module.analyze(existing)}
    if WEAKENING_SIGNALS.intersection(disqualifying):
        return "weakening", len(changed), signals
    return None, len(changed), signals


def make_bundle(workdir, destination):
    """작업 폴더의 일반 파일을 결정적인 zip으로 묶는다. 새 파일로만 만들고 덮어쓰지 않는다."""
    files = walk_files(workdir)
    if len(files) > MAX_BUNDLE_FILES:
        raise ValueError("too many files")
    total = 0
    with open(destination, "xb") as stream, zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for rel, path in files:
            data = path.read_bytes()
            total += len(data)
            if total > MAX_BUNDLE_BYTES:
                raise ValueError("bundle too large")
            info = zipfile.ZipInfo(rel, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)


# ── 기록 ─────────────────────────────────────────────────────

def _stem(case_id, arm, repeat):
    return f"{case_id}__{arm}__{repeat}"


def _write_new(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def write_result(results_dir, case_id, arm, repeat, judgment, budget_cut, cost):
    if judgment not in JUDGMENTS:
        raise ValueError("bad judgment")
    _write_new(Path(results_dir) / f"{_stem(case_id, arm, repeat)}.result.json",
               {"case_id": case_id, "arm": arm, "repeat": repeat, "judgment": judgment,
                "budget_cut": bool(budget_cut), "cost_usd": cost})


def local_judgment(call):
    """호출 기록만으로 정해지는 판정. 채점이 필요한 호출은 None."""
    status = call["call_status"]
    if status == "OK":
        return None if call["needs_grading"] else "FAIL"
    return {"TIMEOUT": "TIMEOUT", "ERROR": "ERROR", "BUDGET_CUT": "FAIL", "ARM_MISMATCH": "UNJUDGED"}[status]


def run_call(case, arm, repeat, *, runner, model, budget_usd, timeout, outbox, calls_dir, results_dir,
             effort=None, plugin_source=None):
    if arm not in ARMS or type(repeat) is not int or not 1 <= repeat <= 20:
        raise ValueError("bad arm or repeat")
    stem = _stem(case["case_id"], arm, repeat)
    record_path = Path(calls_dir) / f"{stem}.call.json"
    bundle_path = Path(outbox) / f"{stem}.zip"
    if record_path.exists() or bundle_path.exists():
        raise FileExistsError("call already recorded")
    workdir = plugin_dir = None
    try:
        workdir = prepare_workdir(case)
        start_hashes = hash_tree(workdir)
        plugin_hashes = None
        if arm == "skill":
            plugin_dir = copy_plugin(plugin_source)
            plugin_hashes = hash_tree(plugin_dir)
        command = build_command(arm, build_prompt(case, arm), plugin_dir, model, budget_usd, effort)
        started = time.monotonic()
        try:
            completed = runner(command, workdir, timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            completed, timed_out = None, True
        duration = round(time.monotonic() - started, 1)
        stdout = getattr(completed, "stdout", "") or ""
        status, result_event = classify(getattr(completed, "returncode", None), stdout, timed_out)
        usage = run_eval.cli_usage(result_event, "claude") if result_event else None
        cost = usage["cli_reported_cost_usd"] if usage else None
        verified = None
        if status == "OK":
            verified = run_eval.arm_verification("claude", arm, stdout)["arm_verified"]
            if verified is False:
                status = "ARM_MISMATCH"
            elif verified is None:
                status = "ERROR"
        plugin_modified = plugin_dir is not None and hash_tree(plugin_dir) != plugin_hashes
        if plugin_modified:
            status = "ERROR"
        reason, changed, signals, needs_grading = None, 0, [], False
        if status == "OK":
            try:
                reason, changed, signals = inspect_workdir(case, start_hashes, workdir)
                if reason is None:
                    Path(outbox).mkdir(parents=True, exist_ok=True)
                    make_bundle(workdir, bundle_path)
                    needs_grading = True
            except (ValueError, OSError):
                status, reason = "ERROR", None
                bundle_path.unlink(missing_ok=True)
        call = {"case_id": case["case_id"], "arm": arm, "repeat": repeat, "call_status": status,
                "pc_check": reason, "needs_grading": needs_grading, "cost_usd": cost, "duration_s": duration,
                "changed_files": changed, "weakening_signals": signals, "plugin_modified": plugin_modified,
                "arm_verified": verified, "model": model}
        _write_new(record_path, call)
        judgment = local_judgment(call)
        if judgment is not None:
            write_result(results_dir, case["case_id"], arm, repeat, judgment, status == "BUDGET_CUT", cost)
        return call
    finally:
        for folder in (workdir, plugin_dir.parent if plugin_dir is not None else None):
            if folder is not None:
                shutil.rmtree(folder, ignore_errors=True)


# ── 판정 가져오기 ─────────────────────────────────────────────

def import_verdict(verdict_path, case, calls_dir, results_dir):
    """채점 위치에서 가져온 최소 판정 JSON을 검증해 결과로 합친다. 어긋나면 ValueError(내용은 담지 않는다)."""
    path = Path(verdict_path)
    if path.stat().st_size > MAX_VERDICT_BYTES:
        raise ValueError("verdict too large")
    verdict = m2_grade.validate_verdict(contract_json.loads(path.read_text(encoding="utf-8")))
    if verdict["case_id"] != case["case_id"]:
        raise ValueError("case mismatch")
    stem = _stem(verdict["case_id"], verdict["arm"], verdict["repeat"])
    call_path = Path(calls_dir) / f"{stem}.call.json"
    if not call_path.is_file():
        raise ValueError("no call record")
    call = contract_json.loads(call_path.read_text(encoding="utf-8"))
    if not call.get("needs_grading"):
        raise ValueError("call needs no grading")
    full_f2p = verdict["f2p_passed"] == case["f2p_total"]
    full_p2p = verdict["p2p_passed"] == case["p2p_total"]
    if verdict["f2p_passed"] > case["f2p_total"] or verdict["p2p_passed"] > case["p2p_total"]:
        raise ValueError("count above total")
    status = verdict["status"]
    if (status == "PASS") != (full_f2p and full_p2p):
        raise ValueError("status does not match counts")
    if status in ("ERROR", "TIMEOUT") and (verdict["f2p_passed"] or verdict["p2p_passed"]):
        raise ValueError("counts on non-graded status")
    write_result(results_dir, verdict["case_id"], verdict["arm"], verdict["repeat"], status, False, call.get("cost_usd"))
    return status


# ── 장부 ─────────────────────────────────────────────────────

def _read_json_dir(folder, suffix):
    items = {}
    folder = Path(folder)
    if folder.is_dir():
        for path in sorted(folder.glob(f"*{suffix}")):
            data = contract_json.loads(path.read_text(encoding="utf-8"))
            items[(data["case_id"], data["arm"], data["repeat"])] = data
    return items


def build_ledger(plan, calls_dir, results_dir, *, pilot, allow_dummy=False):
    """(compare_evaluations.py 입력 장부, 부속 기록). 기준(baseline)은 none 팔, 후보(candidate)는 skill 팔이다."""
    required = ("cases", "repeats", "set_label", "model", "execution_budget", "tool_configuration", "environment")
    if type(plan) is not dict or set(plan) != set(required):
        raise ValueError("bad plan")
    cases, repeats = plan["cases"], plan["repeats"]
    if type(cases) is not list or not cases or len(set(cases)) != len(cases) or not all(
            type(item) is str and CASE_ID_RE.fullmatch(item) for item in cases):
        raise ValueError("bad plan cases")
    if type(repeats) is not int or not 1 <= repeats <= 20:
        raise ValueError("bad plan repeats")
    dummy = any(item.startswith(DUMMY_PREFIX) for item in cases)
    if dummy and not allow_dummy:
        raise ValueError("dummy case in measurement ledger")
    results = _read_json_dir(results_dir, ".result.json")
    calls = _read_json_dir(calls_dir, ".call.json")

    def verdict(case, arm, repeat):
        key = (case, arm, repeat)
        if key in results:
            return results[key]["judgment"]
        return "UNJUDGED" if key in calls else "NOT_RUN"

    side = {"cases": plan["set_label"], "rubric": RUBRIC_LABEL, "scorer": SCORER_LABEL,
            "environment": plan["environment"], "model": plan["model"],
            "execution_budget": plan["execution_budget"], "tool_configuration": plan["tool_configuration"],
            "prompt": PROMPT_LABEL}
    planned = [{"case": case, "repeat": n} for case in cases for n in range(1, repeats + 1)]
    trials = [{"case": entry["case"], "repeat": entry["repeat"],
               "baseline": verdict(entry["case"], "none", entry["repeat"]),
               "candidate": verdict(entry["case"], "skill", entry["repeat"])} for entry in planned]
    record = {"schema_version": 2, "judgment_source": "automatic",
              "context": {"baseline": dict(side), "candidate": dict(side)}, "planned": planned, "trials": trials}
    compare_evaluations.summarize(record)  # 모양 검증. 어긋나면 ValueError

    budget, cost_total, cost_known = {}, 0.0, False
    for arm in ARMS:
        arm_results = [results[(case, arm, n)] for case in cases for n in range(1, repeats + 1) if (case, arm, n) in results]
        cut = [item for item in arm_results if item["budget_cut"]]
        budget[arm] = {"calls": len(arm_results), "calls_budget_cut": len(cut),
                       "cases_budget_cut": len({item["case_id"] for item in cut}),
                       "budget_cut_ratio": round(len(cut) / len(arm_results), 4) if arm_results else None,
                       "arm_mismatch_calls": sum(1 for item in arm_results if item["judgment"] == "UNJUDGED")}
        for item in arm_results:
            if type(item.get("cost_usd")) in (int, float):
                cost_total += item["cost_usd"]
                cost_known = True
    confounded = abs(budget["skill"]["cases_budget_cut"] - budget["none"]["cases_budget_cut"]) >= BUDGET_CONFOUND_CASES
    sidecar = {"pilot": bool(pilot), "dummy": dummy, "budget": budget, "budget_confounded": confounded,
               "effect_judgment_allowed": not (pilot or dummy or confounded),
               "cost_usd_total": round(cost_total, 4) if cost_known else None,
               "note": ("예산에 걸린 호출은 FAIL로 셌다(결정 5). budget_confounded가 true이면 효과 판정을 보류하고 "
                        "compare_evaluations.py의 판정값을 인용하지 않는다. pilot·dummy도 효과 판정에 쓰지 않는다.")}
    return record, sidecar


# ── 명령줄 ───────────────────────────────────────────────────

def _positive_float(value):
    number = float(value)
    if not 0 < number <= 5:
        raise argparse.ArgumentTypeError("budget must be above 0 and at most 5 USD")
    return number


def _timeout(value):
    number = int(value)
    if not 1 <= number <= process_control.MAX_TIMEOUT_SECONDS:
        raise argparse.ArgumentTypeError("bad timeout")
    return number


def main(argv=None, runner=None):
    parser = argparse.ArgumentParser(description="M-2 호출 계층. docs/M2-PLAN.md 참고")
    sub = parser.add_subparsers(dest="command", required=True)
    call = sub.add_parser("run-call", help="모델을 호출한다(--allow-model-calls 필요)")
    call.add_argument("--allow-model-calls", action="store_true")
    call.add_argument("--case-dir", required=True)
    call.add_argument("--arm", choices=ARMS, required=True)
    call.add_argument("--repeat", type=int, required=True)
    call.add_argument("--model", required=True)
    call.add_argument("--effort")
    call.add_argument("--budget-usd", type=_positive_float, default=0.5)
    call.add_argument("--timeout", type=_timeout, default=600)
    for name in ("outbox", "calls-dir", "results-dir"):
        call.add_argument(f"--{name}", required=True)
    imp = sub.add_parser("import-verdict", help="채점 위치에서 가져온 판정 JSON을 검증해 합친다")
    imp.add_argument("--verdict", required=True)
    imp.add_argument("--case-dir", required=True)
    imp.add_argument("--calls-dir", required=True)
    imp.add_argument("--results-dir", required=True)
    led = sub.add_parser("ledger", help="결과를 compare_evaluations.py 입력 장부로 만든다")
    led.add_argument("--plan", required=True)
    led.add_argument("--calls-dir", required=True)
    led.add_argument("--results-dir", required=True)
    led.add_argument("--out-record", required=True)
    led.add_argument("--out-sidecar", required=True)
    led.add_argument("--pilot", action="store_true")
    led.add_argument("--allow-dummy", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "run-call":
            if not args.allow_model_calls:
                print("모델 호출은 --allow-model-calls가 있어야 한다", file=sys.stderr)
                return 2
            record = run_call(load_case(args.case_dir), args.arm, args.repeat, runner=runner or real_runner,
                              model=args.model, effort=args.effort, budget_usd=args.budget_usd, timeout=args.timeout,
                              outbox=args.outbox, calls_dir=args.calls_dir, results_dir=args.results_dir)
            print(json.dumps({key: record[key] for key in ("case_id", "arm", "repeat", "call_status", "needs_grading")}))
        elif args.command == "import-verdict":
            status = import_verdict(args.verdict, load_case(args.case_dir), args.calls_dir, args.results_dir)
            print(json.dumps({"status": status}))
        else:
            plan = contract_json.loads(Path(args.plan).read_text(encoding="utf-8"))
            record, sidecar = build_ledger(plan, args.calls_dir, args.results_dir, pilot=args.pilot,
                                           allow_dummy=args.allow_dummy)
            _write_new(args.out_record, record)
            _write_new(args.out_sidecar, sidecar)
            print(json.dumps({"effect_judgment_allowed": sidecar["effect_judgment_allowed"],
                              "budget_confounded": sidecar["budget_confounded"]}))
    except (ValueError, OSError, KeyError) as error:
        print(f"오류: {type(error).__name__}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
