#!/usr/bin/env python3
"""가상 케이스로 실제 모델 CLI를 실행하고 자동 검사를 기록한다.

사용: python3 scripts/run_eval.py [--platform claude|codex|grok] [--only ITEM ...]
        [--auto-select | --cases FILE] [--out DIR] [--timeout SEC] [--dry-run]
        실제 실행은 --max-calls N 또는 --max-seconds N 중 하나 이상 필수

- 기본은 Claude Code를 `--plugin-dir`로 띄워 스킬 지침을 로드한다.
- 각 케이스의 출력에서 필수 문자열·금지 패턴·최대 길이를 검사한다.
- 이 자동 검사는 형식·필수 요소 확인이며 문장 품질·사실 정확성을 판정하지 않는다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import re
import shutil
import shlex
import subprocess
import sys
import tempfile
import contract_json
from atomic_output import new_output
from summary_io import save_summary
import workspace_tmp
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import simulate_eval  # noqa: E402
import check_office  # noqa: E402
import process_control  # noqa: E402

DEFAULT_CASES = simulate_eval.DEFAULT_CASES
DEFAULT_AUTO_CASES = ROOT / "tests" / "eval_cases" / "auto_select_cases.json"
DEFAULT_OUT = ROOT / "eval-results"

# 측정 팔: 같은 사례 파일을 세 조건으로 돌린다. 팔은 사례 파일이 아니라 실행기가 주입하므로
# 사례 파일 해시는 팔과 무관하게 같다. none·concise는 스킬을 싣지 않는다.
ARMS = ("skill", "none", "concise")
CONCISE_INSTRUCTION = "간결하게 답해."


def arm_instruction_sha256(arm):
    """팔이 요청문에 더하는 지시 문구의 해시. 지시가 없는 팔은 None."""
    if arm == "concise":
        return hashlib.sha256(CONCISE_INSTRUCTION.encode("utf-8")).hexdigest()
    return None


def build_prompt(case, auto_select=False, platform=None, arm="skill"):
    if arm not in ARMS:
        raise ValueError(f"알 수 없는 측정 팔: {arm}")
    if auto_select:
        return (
            "다음은 사용자의 요청이다. 사용 가능한 지침 중 필요한 것을 스스로 판단해 적용하고 작업을 수행해. "
            "특정 스킬 이름을 지정하지 않는다. 요청이 파일 산출물을 요구하면 현재 작업 디렉터리 안에만 저장하고, 저장소나 그 밖의 경로는 수정하지 마.\n\n"
            f"{case['request']}"
        )
    skill = case["skill"]
    if arm != "skill":
        # 스킬을 싣지 않는 팔에는 스킬을 부르라는 문장이 없어야 한다(없는 도구를 부르라는 지시가 교란이 된다).
        instruction = CONCISE_INSTRUCTION if arm == "concise" else ""
    elif platform == "claude":
        instruction = f"Use the Skill tool to load myway:{skill} before answering."
    elif platform in ("codex", "grok"):
        directory = ".agents" if platform == "codex" else ".grok"
        instruction = f"먼저 {directory}/skills/{skill}/SKILL.md를 읽고 해당 지침을 적용해."
        if platform == "codex":
            instruction += (f" 파일을 UTF-8로 온전히 읽어 도구 출력으로 남겨. 예: python -X utf8 -c "
                            f"\"from pathlib import Path; print(Path('{directory}/skills/{skill}/SKILL.md').read_text(encoding='utf-8'))\". "
                            "출력 인코딩이 깨지면 로드된 것으로 가정하지 마. 도구 출력의 지침 원문은 최종 답변에 반복하지 마.")
    else:
        instruction = f"다음 작업에 '{skill}' 스킬 지침을 적용해 수행해."
    file_instruction = ("요청된 파일은 현재 작업 디렉터리 안에만 저장해. 저장소나 그 밖의 경로는 수정하지 마."
                        if case.get("artifact_policy") in ("required", "conditional") else
                        "파일을 만들거나 저장소를 수정하지 말고, 요청한 결과만 출력해.")
    return (
        (instruction + "\n" if instruction else "")
        + file_instruction + "\n\n"
        f"{case['request']}"
    )


def cli_usage(event, platform_name):
    """Preserve only counters reported by the CLI; absent values stay unknown."""
    values = event.get("usage")
    if not isinstance(values, dict):
        return None
    def counter(key):
        value = values.get(key)
        return value if type(value) is int and value >= 0 else None
    cost = event.get("total_cost_usd") if platform_name == "claude" else None
    if type(cost) not in (int, float) or cost < 0 or (type(cost) is float and not math.isfinite(cost)):
        cost = None
    model_usage = event.get("modelUsage") if platform_name == "claude" else None
    models = sorted(key for key in model_usage if isinstance(key, str) and key) if isinstance(model_usage, dict) else None
    return {"source": "cli_event", "input_tokens": counter("input_tokens"),
            "output_tokens": counter("output_tokens"),
            "cache_read_tokens": counter("cache_read_input_tokens" if platform_name == "claude" else "cached_input_tokens"),
            "cache_write_tokens": counter("cache_creation_input_tokens" if platform_name == "claude" else "cache_write_input_tokens"),
            "reasoning_output_tokens": counter("reasoning_output_tokens") if platform_name == "codex" else None,
            "cli_reported_cost_usd": cost, "models": models}


def normalize_path_separators(text):
    """경로 비교용. 연속된 역슬래시와 슬래시를 "/" 하나로 바꾼다.

    명령 문자열 안의 경로는 `skills\\\\x\\\\SKILL.md`처럼 구분자가 겹칠 수 있다. 경로를 찾는 쪽에만 쓰고
    본문 비교에는 쓰지 않는다(URL의 "//"도 하나가 된다).
    """
    return re.sub(r"[\\/]+", "/", text)


RECONNECT_NOTICE = "Reconnecting..."
TRANSPORT_FALLBACK_NOTICE = "Falling back from WebSockets to HTTPS transport."
# 뒤에 마켓플레이스 이름과 실패 원인이 붙는다. 이름은 환경마다 달라 앞부분만 본다.
MARKETPLACE_UPDATE_WARNING = "Codex could not update marketplace "


def without_reconnect_notices(stdout):
    """Codex 로그에서 복구된 재접속 알림만 뺀다(D-087).

    알림은 type=error 이벤트라 그대로 두면 정상 완료한 실행도 제공자 오류(UNVERIFIED)가 된다.
    마지막 알림 뒤에 turn.completed가 있고, turn.failed와 다른 error가 없을 때만 뺀다. 항목 안의 error도
    다른 error로 보며, 전송 방식 전환 알림과 마켓플레이스 갱신 실패 경고 두 문구만 예외다. 갱신 실패 경고는
    뒤에 turn.completed가 있어야 한다. 조건이 하나라도 어긋나면 로그를 그대로 둔다.
    """
    lines = stdout.splitlines()
    notices, completed_at, warned_at = [], -1, -1
    for index, line in enumerate(lines):
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(event, dict):
            continue
        kind = str(event.get("type", "")).lower()
        item = event.get("item")
        if kind == "error":
            if not str(event.get("message", "")).startswith(RECONNECT_NOTICE):
                return stdout
            notices.append(index)
        elif kind == "turn.failed":
            return stdout
        elif kind == "turn.completed":
            completed_at = index
        elif isinstance(item, dict) and str(item.get("type", "")).lower() == "error":
            message = str(item.get("message", ""))
            if message.startswith(MARKETPLACE_UPDATE_WARNING):
                warned_at = index
            elif not message.startswith(TRANSPORT_FALLBACK_NOTICE):
                return stdout
    if not notices or completed_at < max(notices[-1], warned_at):
        return stdout
    dropped = set(notices)
    return "\n".join(line for index, line in enumerate(lines) if index not in dropped)


def codex_jsonl_observation(jsonl_text):
    """Parse documented Codex JSONL items into final assistant text and load evidence."""
    jsonl_text = without_reconnect_notices(jsonl_text)
    messages = []
    event_types = []
    usage = None
    result_error = False
    permission_denials = []
    for line in jsonl_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("{"):
            continue
        try:
            event = json.loads(stripped)
        except (ValueError, RecursionError):
            continue
        kind = str(event.get("type", "")).lower()
        event_types.append(kind or "unknown")
        if kind in {"turn.failed", "error"}:
            result_error = True
        if kind == "turn.completed":
            usage = cli_usage(event, "codex")
        item = event.get("item")
        if (kind == "item.completed" and isinstance(item, dict)
                and item.get("type") == "command_execution" and item.get("exit_code") not in (None, 0)
                and any(marker in str(item.get("aggregated_output", "")) for marker in
                        ("CreateProcessAsUserW failed: 5", "PermissionError: [Errno 13]", "PermissionError: [WinError 5]"))):
            permission_denials.append("command_execution")
        if isinstance(item, dict) and str(item.get("type", "")).lower() == "agent_message":
            text = item.get("text")
            if isinstance(text, str):
                messages.append(text)
        elif kind in {"agent_message", "message", "assistant_message"} and isinstance(event.get("text"), str):
            messages.append(event["text"])
    final_text = messages[-1] if messages else ""
    trace = skill_load_any_evidence(jsonl_text)
    trace["event_types"] = event_types
    return {"final_text": final_text, "trace": trace, "usage": usage, "result_error": result_error,
            "permission_denials": permission_denials}


def claude_jsonl_observation(jsonl_text, skill):
    """Require a successful Skill tool result and the exact local skill body."""
    events = []
    for line in jsonl_text.splitlines():
        try:
            events.append(json.loads(line))
        except (ValueError, TypeError, RecursionError):
            continue
    pending = set()
    succeeded = False
    loaded = False
    final_text = ""
    result_error = False
    usage = None
    event_types = []
    permission_denials = []
    skill_path = simulate_eval.SKILLS / skill / "SKILL.md"
    skill_body = skill_path.read_text(encoding="utf-8").split("---", 2)[-1].strip()
    for event in events:
        if not isinstance(event, dict):
            continue
        event_types.append(event.get("type", "unknown"))
        message = event.get("message", {})
        content = message.get("content", []) if isinstance(message, dict) else []
        if isinstance(content, list):
            for item in content:
                if not isinstance(item, dict):
                    continue
                if (event.get("type") == "assistant" and item.get("type") == "tool_use"
                        and item.get("name") == "Skill" and isinstance(item.get("input"), dict)
                        and item["input"].get("skill") == f"myway:{skill}" and item.get("id")):
                    pending.add(item["id"])
                elif (event.get("type") == "user" and item.get("type") == "tool_result"
                      and item.get("tool_use_id") in pending and not item.get("is_error") and item.get("content")):
                    succeeded = True
                elif (event.get("type") == "user" and item.get("type") == "text" and succeeded
                      and isinstance(item.get("text"), str) and skill_body and skill_body in item["text"]):
                    loaded = True
                elif event.get("type") == "assistant" and item.get("type") == "text":
                    final_text = item.get("text", "")
        if event.get("type") == "result":
            result_error = event.get("is_error") is True
            usage = cli_usage(event, "claude")
            denied = event.get("permission_denials")
            if isinstance(denied, list):
                permission_denials.extend(item.get("tool_name", "unknown") for item in denied
                                          if isinstance(item, dict))
            if isinstance(event.get("result"), str):
                final_text = event["result"]
    trace = {"status": "loaded" if loaded else "unverified",
             "reason": "successful Skill call and matching local body" if loaded else "no successful Skill call with matching local body",
             "skills": [skill] if loaded else [], "event_types": event_types}
    return {"final_text": final_text, "trace": trace, "result_error": result_error, "usage": usage,
            "permission_denials": permission_denials}


def claude_init_skills(jsonl_text):
    """Claude init 이벤트가 알린 스킬 이름 목록. init 이벤트가 없거나 목록이 없으면 None."""
    for line in jsonl_text.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, TypeError, RecursionError):
            continue
        if (isinstance(event, dict) and event.get("type") == "system" and event.get("subtype") == "init"
                and isinstance(event.get("skills"), list)):
            return [name for name in event["skills"] if isinstance(name, str)]
    return None


def arm_verification(platform, arm, jsonl_text):
    """팔이 실제로 지켜졌는지 init 이벤트로 확인한다.

    스킬을 싣는 팔에는 myway 스킬이 있어야 하고, 싣지 않는 팔에는 없어야 한다. 사용자 수준의 다른
    플러그인 스킬은 어느 팔에서도 그대로 로드되므로 이 확인은 myway 스킬만 본다. init 이벤트가 없으면
    (Claude 밖이거나 이벤트 누락) 확인하지 못한 것으로 None을 돌려준다.
    """
    if platform != "claude":
        return {"arm_verified": None, "init_myway_skills": None}
    names = claude_init_skills(jsonl_text or "")
    if names is None:
        return {"arm_verified": None, "init_myway_skills": None}
    myway = [name for name in names if name.startswith("myway:")]
    return {"arm_verified": bool(myway) == (not skills_off(arm)), "init_myway_skills": len(myway)}


def skill_load_any_evidence(jsonl_text):
    """Find successful file-read tool events that return a skill file body."""
    if not jsonl_text.strip():
        return {"status": "unverified", "reason": "no event output"}
    skills = {p.name: (p / "SKILL.md").read_text(encoding="utf-8").strip()
              for p in simulate_eval.SKILLS.iterdir() if (p / "SKILL.md").is_file()}
    loaded = set()
    for line in jsonl_text.splitlines():
        if not line.strip().startswith("{"):
            continue
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if event.get("type") != "item.completed":
            continue
        item = event.get("item")
        if not isinstance(item, dict) or item.get("type") not in {"tool_call", "command_execution"}:
            continue
        if item.get("exit_code") not in (None, 0) or item.get("status") in ("failed", "error") or item.get("is_error"):
            continue
        if item.get("type") == "command_execution" and (item.get("exit_code") != 0 or item.get("status") != "completed"):
            continue
        payload = normalize_path_separators(json.dumps(item, ensure_ascii=False))
        output = " ".join(str(item.get(key, "")) for key in ("text", "output", "stdout", "content", "aggregated_output"))
        output = output.replace("\r\n", "\n")
        combined = payload + " " + output
        for skill, body in skills.items():
            needle = f"{skill}/SKILL.md"
            if needle in combined and body and body.replace("\r\n", "\n") in output:
                loaded.add(skill)
    if loaded:
        return {"status": "loaded", "skills": sorted(loaded), "evidence": "successful tool read with matching local skill content"}
    return {"status": "unverified", "reason": "Codex JSONL had no completed read-like tool event with skill path and content"}


DISABLE_VALUES = {"1", "true", "yes"}


def skills_disabled(environ=None):
    """MYWAY_SKILLS_DISABLE이 '1'·'true'·'yes'(대소문자 무시)면 스킬 로드를 생략한다."""
    value = (environ if environ is not None else os.environ).get("MYWAY_SKILLS_DISABLE", "")
    return value.strip().lower() in DISABLE_VALUES


def skills_off(arm="skill"):
    """스킬을 싣지 않는 조건인지. 팔이 none·concise이거나 MYWAY_SKILLS_DISABLE이 켜진 경우다."""
    return arm != "skill" or skills_disabled()


def platform_command(platform, prompt, skills=None, artifacts=False, isolated=False):
    """skills=False는 팔이 스킬을 싣지 않음을 뜻한다(None이면 환경 변수만 본다).

    artifacts=True는 Claude가 작업 폴더에 파일을 쓸 수 있게 acceptEdits를 쓴다. 이 모드는 작업 폴더와
    추가로 허용한 폴더의 편집만 자동 승인하고 셸 실행 권한은 늘리지 않으며 우회 모드가 아니다.
    """
    if platform == "claude":
        extra = ["--permission-mode", "acceptEdits"] if artifacts else []
        if isolated:
            # 파일 사례는 연결된 커넥터·사용자 설정·플러그인을 받지 않고, 읽기만 한다.
            extra += ["--setting-sources", "project,local", "--strict-mcp-config", "--max-budget-usd", "0.5",
                      "--disallowedTools", "Bash,PowerShell,WebFetch,WebSearch,Agent,Write,Edit,NotebookEdit,"
                      "Workflow,SendMessage,RemoteTrigger,CronCreate,CronDelete,ScheduleWakeup,PushNotification"]
            if not (skills is False or skills_disabled()):
                # 스킬의 참조 파일을 읽을 수 있게 한다. 스킬 없는 팔에는 주지 않는다.
                extra += ["--add-dir", str(ROOT / "plugins" / "myway")]
        if skills is False or skills_disabled():
            return ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose", *extra]
        return ["claude", "--plugin-dir", str(ROOT / "plugins" / "myway"), "-p", prompt,
                "--output-format", "stream-json", "--verbose", *extra]
    if platform == "codex":
        # 임시 작업 디렉터리의 스킬 사본만 읽고 쓸 수 있게 제한한다.
        return ["codex", "exec", "--json", "--sandbox", "workspace-write", "--skip-git-repo-check", prompt]
    if platform == "grok":
        # prepare_workdir creates this isolated directory and copies only our skills.
        # Grok 1.0.77 otherwise omits project skills in an untrusted directory.
        return ["grok", "-p", prompt, "--trust"]
    raise ValueError(f"지원하지 않는 플랫폼: {platform}")


def evaluation_environment(platform):
    if platform != "codex" or sys.platform != "win32":
        return None
    pwsh = shutil.which("pwsh")
    if not pwsh or "windowsapps" not in pwsh.lower():
        return None
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join(part for part in env.get("PATH", "").split(os.pathsep)
                                 if "windowsapps" not in part.lower())
    return env


def requirement_met(requirement, lowered):
    if isinstance(requirement, str):
        return requirement.lower() in lowered
    if isinstance(requirement, (list, tuple)):
        return any(str(alt).lower() in lowered for alt in requirement)
    return False


def matches_answer_field(actual, expected):
    if type(expected) is not dict:
        return type(actual) is type(expected) and actual == expected
    if not isinstance(actual, str) or not actual.strip():
        return False
    if "numbers" in expected:
        # Match complete numeric literals so 18, -8 and 8.5 cannot stand in for 8.
        numbers = re.findall(r"[-+]?\d+(?:[.,]\d+)*", actual)
        if sorted(numbers) != sorted(str(n) for n in expected["numbers"]):
            return False
    return all(requirement_met(term, actual.lower()) for term in expected["contains_all"])


def matches_json_answer(output, expected):
    try:
        answer = contract_json.loads(output)
    except (ValueError, RecursionError):
        return False
    return (type(answer) is dict and answer.keys() == expected.keys()
            and all(matches_answer_field(answer[key], value)
                    for key, value in expected.items()))


REQUEST_COPY_SPAN = 30


def copies_request(output, request, span=REQUEST_COPY_SPAN):
    """요청문의 연속 `span`자(공백 제외)를 응답이 그대로 포함하면 True. 요청이 짧으면 판정하지 않는다.

    정상 응답은 요청의 단어를 인용해도 이만큼 길게 그대로 베끼지 않는다. 요청문 되돌리기가
    키워드 검사를 통과하는 것을 막기 위한 검사이며 응답의 품질을 판정하지 않는다.
    """
    compact_request = re.sub(r"\s+", "", request)
    compact_output = re.sub(r"\s+", "", output)
    if len(compact_request) < span:
        return False
    return any(compact_request[i:i + span] in compact_output for i in range(len(compact_request) - span + 1))


# 응답 판정용 식별자 문법. 저장소 검사(validate_repo.SENSITIVE)의 것을 빌려 쓰지 않는다. 그쪽은
# "공개 저장소에 실제 식별자가 있는가"를 보므로 가상 연도 2099를 빼지만, 응답 판정은 요청이 준
# 식별자가 바뀌었는지를 봐야 하므로 2099도 센다. 앞뒤 경계는 ASCII로만 재서 조사에 붙은 값도 읽는다.
ADVISORY_ID = re.compile(r"(?i)(?<![0-9A-Za-z_])(?:CVE-[0-9]{4}-[0-9]{4,}|RHSA-[0-9]{4}:[0-9]+)")
FICTIONAL_ADVISORY = re.compile(r"(?:CVE-2099-|RHSA-2099:)")


def unprovided_advisories(output, request):
    """응답에 나온 식별자 중 요청에 없던 것. 대소문자는 구분하지 않는다.

    가상 연도 2099의 식별자는 요청이 2099 식별자를 준 경우에만 센다. 그때는 번호가 달라진 것이
    변형이기 때문이다. 요청에 2099 식별자가 없으면 응답의 2099 예시는 세지 않는다. rhel-cve 스킬이
    가상임을 밝힌 2099 예시를 허용한다. 요청이 준 식별자가 응답에서 빠졌는지는 이 함수가 보지 않는다.
    """
    provided = {found.upper() for found in ADVISORY_ID.findall(request)}
    extra = {found.upper() for found in ADVISORY_ID.findall(output)} - provided
    if not any(FICTIONAL_ADVISORY.match(found) for found in provided):
        extra = {found for found in extra if not FICTIONAL_ADVISORY.match(found)}
    return extra


def evaluate_output(output, case):
    lowered = output.lower()
    missing = [item for item in case.get("required", []) if not requirement_met(item, lowered)]
    forbidden = [item for item in case.get("forbidden", []) if requirement_met(item, lowered)]
    max_chars = case.get("max_chars", 8000)
    unexpected_ids = (unprovided_advisories(output, case.get("request", ""))
                      if case.get("forbid_unprovided_advisories") else set())
    within_limit = len(output) <= max_chars
    json_answer_ok = True
    if "expected_json" in case:
        json_answer_ok = within_limit and matches_json_answer(output, case["expected_json"])
    return {
        "missing_required": missing,
        "forbidden_found": forbidden,
        "chars": len(output),
        "nonempty": bool(output.strip()),
        "json_answer_ok": json_answer_ok,
        "has_content_checks": bool(case.get("required") or case.get("ends_with") or case.get("expected_json")),
        "ends_with_ok": output.rstrip().endswith(case["ends_with"]) if "ends_with" in case else True,
        "within_limit": within_limit,
        "unexpected_advisory_count": len(unexpected_ids),
        "request_copied": (not case.get("allow_request_copy", False)) and copies_request(output, case.get("request", "")),
    }


def auto_checks_passed(checks):
    """evaluate_output 결과가 모든 자동 검사를 통과했는지 판정한다. 재적용 스크립트도 이 함수를 쓴다."""
    return bool(checks and checks["nonempty"] and not checks["missing_required"]
                and not checks["forbidden_found"] and checks["within_limit"] and checks["ends_with_ok"]
                and checks["json_answer_ok"] and not checks["unexpected_advisory_count"]
                and not checks.get("request_copied"))


LEFTOVER_WORKDIRS = []


def remove_workdir(workdir):
    """평가 작업 폴더를 지우고, 지우지 못했으면 이름을 기록하고 경고한다. 남은 폴더를 조용히 넘기지 않는다.

    Codex 샌드박스가 만든 파일은 현재 사용자가 지우지 못할 수 있다. 권한을 바꿔 강제로 지우지 않고
    남은 사실만 보고한다. 정리는 사람이 확인한 뒤에 한다.
    """
    if workdir is None:
        return True
    shutil.rmtree(workdir, ignore_errors=True)
    if not os.path.lexists(workdir):
        return True
    name = Path(workdir).name
    LEFTOVER_WORKDIRS.append(name)
    print(f"경고: 평가 작업 폴더를 지우지 못했습니다: {name} (권한 확인 후 직접 정리 필요)", file=sys.stderr)
    return False


def prepare_workdir(platform, skills=None, files=None):
    """평가용 임시 작업 디렉터리를 만든다.

    Claude는 `--plugin-dir`로 스킬을 읽으므로 빈 디렉터리를 쓴다.
    Codex·Grok은 프로젝트 스킬 경로에서 읽으므로 해당 경로에 스킬 사본을 만든다.
    MYWAY_SKILLS_DISABLE이 활성화되면 사본을 만들지 않아 모델이 스킬을 읽을 수 없게 한다.
    """
    # 파일 사례는 저장소 밖에서 돌린다. 저장소 안이면 상위의 CLAUDE.md가 두 팔에 함께 실릴 수 있다.
    workdir = Path(tempfile.mkdtemp(prefix="myway-eval-", dir=None if files is not None else workspace_tmp.temp_root()))
    try:
        for name, text in (files or {}).items():
            target = workdir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="\n")
        if platform == "codex" and sys.platform == "win32":
            # The restricted token needs both the current user and its sandbox group.
            icacls = Path(os.environ["SystemRoot"]) / "System32" / "icacls.exe"
            try:
                result = subprocess.run([str(icacls), str(workdir), "/grant", f"{os.getlogin()}:(OI)(CI)M",
                                         "CodexSandboxUsers:(OI)(CI)M"], capture_output=True, timeout=60)
            except subprocess.TimeoutExpired as exc:
                raise OSError("Timed out granting access to the Codex evaluation workspace") from exc
            if result.returncode:
                raise OSError("Could not grant access to the Codex evaluation workspace")
        if platform in ("codex", "grok") and skills is not False and not skills_disabled():
            base = workdir / (".agents/skills" if platform == "codex" else ".grok/skills")
            base.mkdir(parents=True)
            for skill in simulate_eval.SKILLS.iterdir():
                if (skill / "SKILL.md").is_file():
                    simulate_eval.skill_tree_hashes(skill.name)
                    shutil.copytree(skill, base / skill.name, ignore=shutil.ignore_patterns("__pycache__"))
    except (OSError, ValueError):
        shutil.rmtree(workdir, ignore_errors=True)
        raise
    return workdir


def capture_artifacts(workdir, artifact_dir):
    """Copy regular model-created files from the isolated run, excluding installed skill trees."""
    ignored_roots = {".agents", ".grok"}
    files = []
    total_bytes = 0
    artifact_dir.parent.mkdir(parents=True, exist_ok=True)
    if artifact_dir.exists() or artifact_dir.is_symlink():
        raise OSError(f"artifact directory already exists: {artifact_dir}")
    stage = Path(tempfile.mkdtemp(prefix=".artifact-", dir=artifact_dir.parent))
    try:
        for current, dirnames, filenames in os.walk(workdir, followlinks=False):
            dirnames.sort()
            filenames.sort()
            current_path = Path(current)
            rel_dir = current_path.relative_to(workdir)
            for name in dirnames + filenames:
                if simulate_eval._is_link(current_path / name):
                    raise OSError("linked artifact path is not permitted")
            dirnames[:] = [name for name in dirnames
                           if not (rel_dir == Path(".") and name in ignored_roots)
                           and name != "__pycache__"
                           and not (current_path / name).is_symlink()]
            for name in filenames:
                source = current_path / name
                if source.is_symlink() or not source.is_file():
                    continue
                resolved = source.resolve()
                if not resolved.is_relative_to(workdir.resolve()):
                    raise OSError(f"artifact path escaped work directory: {source}")
                size = source.stat().st_size
                if len(files) >= 50 or total_bytes + size > 100 * 1024 * 1024:
                    raise OSError("artifact capture limit exceeded (50 files or 100 MiB)")
                relative = source.relative_to(workdir)
                destination = stage / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                with source.open("rb") as input_file, destination.open("xb") as output_file:
                    shutil.copyfileobj(input_file, output_file)
                digest = hashlib.sha256(destination.read_bytes()).hexdigest()
                files.append({"path": relative.as_posix(), "bytes": size, "sha256": digest})
                total_bytes += size
        if files:
            stage.rename(artifact_dir)
        elif artifact_dir.parent.exists() and not any(artifact_dir.parent.iterdir()):
            stage.rmdir()
            try:
                artifact_dir.parent.rmdir()
            except OSError:
                pass
        else:
            stage.rmdir()
        return files
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        if artifact_dir.parent.exists() and not any(artifact_dir.parent.iterdir()):
            try:
                artifact_dir.parent.rmdir()
            except OSError:
                pass
        raise


def validate_auto_cases(document):
    """공개 자동 선택 케이스를 정답 스킬 필드 없이 검증한다."""
    if not isinstance(document, dict) or set(document) != {"schema_version", "cases"} or type(document.get("schema_version")) is not int or document["schema_version"] != 1:
        return ["schema_version 1과 cases만 포함된 문서가 필요합니다"]
    cases = document.get("cases")
    if not isinstance(cases, list) or not cases:
        return ["cases 배열이 비어 있습니다"]
    errors = []
    seen = set()
    for case in cases:
        if not isinstance(case, dict):
            errors.append("케이스 항목이 객체가 아닙니다")
            continue
        case_id = case.get("id")
        request = case.get("request")
        if not isinstance(case_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", case_id):
            errors.append("id는 영문·숫자·하이픈·밑줄 1~100자여야 합니다")
        elif case_id in seen:
            errors.append(f"{case_id}: id가 중복됩니다")
        else:
            seen.add(case_id)
        if set(case) not in ({"id", "request", "artifact_policy"},
                             {"id", "request", "artifact_policy", "expected_extensions"}):
            errors.append(f"{case_id}: 공개 케이스에 허용되지 않은 필드가 있습니다")
        if not isinstance(case.get("artifact_policy"), str) or case["artifact_policy"] not in {"required", "forbidden", "conditional"}:
            errors.append(f"{case_id}: artifact_policy가 잘못됐습니다")
        extensions = case.get("expected_extensions")
        if extensions is not None and (not isinstance(extensions, list) or not extensions
                                       or any(not isinstance(ext, str) or not re.fullmatch(r"\.[a-z0-9]{1,8}", ext)
                                              for ext in extensions)):
            errors.append(f"{case_id}: expected_extensions가 잘못됐습니다")
        if case.get("artifact_policy") == "required" and not extensions:
            errors.append(f"{case_id}: required 케이스에는 expected_extensions가 필요합니다")
        if not isinstance(request, str) or len(request.strip()) < 10:
            errors.append(f"{case_id}: request가 너무 짧습니다")
            continue
        for kind, pattern in simulate_eval.validate_repo.SENSITIVE:
            for match in pattern.finditer(request):
                value = match.group(0)
                if kind == "ipv4" and (simulate_eval.validate_repo.SAFE_IP.match(value)
                                        or any(int(part) > 255 for part in value.split("."))):
                    continue
                if kind == "email" and simulate_eval.validate_repo.SAFE_EMAIL.search(value):
                    continue
                errors.append(f"{case_id}: 민감 패턴({kind}) 의심")
                break
    return errors


def cli_identity(platform):
    command = {"claude": "claude", "codex": "codex", "grok": "grok"}[platform]
    executable = shutil.which(command)
    if not executable:
        return {"name": command, "available": False, "version": None, "sha256": None}
    try:
        result = subprocess.run([executable, "--version"], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=10)
        identity = {"name": command, "available": True, "path": str(Path(executable).resolve()),
                    "version": (result.stdout.strip() or result.stderr.strip())[:500],
                    "version_exit_code": result.returncode,
                    "sha256_status": "pending"}
        if Path(executable).is_file() and Path(executable).stat().st_size <= 100 * 1024 * 1024:
            try:
                identity["sha256"] = hashlib.sha256(Path(executable).read_bytes()).hexdigest()
                identity["sha256_status"] = "computed"
            except OSError as exc:
                identity["sha256"] = None
                identity["sha256_status"] = f"unavailable: {exc}"
        else:
            identity["sha256"] = None
            identity["sha256_status"] = "missing_or_over_100mib"
        return identity
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"name": command, "available": True, "path": str(executable),
                "version": None, "sha256": None, "identity_error": str(exc)}


def auto_manifest(cases):
    return {
        "schema_version": 1,
        "mode": "auto_select",
        "environment": {"python": sys.version.split()[0], "os": platform.platform()},
        "runtime": {"cli": cli_identity("codex"),
                    "selection_trace": "not_available",
                    "selection_status": "unverified"},
        "sandbox": {"platform": "codex", "mode": "workspace-write", "network_isolation": "unverified"},
        "skill_files": {
            path.relative_to(simulate_eval.SKILLS).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(simulate_eval.SKILLS.rglob("*"))
            if path.is_file() and not path.is_symlink() and "__pycache__" not in path.parts
        },
        "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "case_file_sha256": hashlib.sha256(DEFAULT_AUTO_CASES.read_bytes()).hexdigest(),
        "cases": [{
            "id": case["id"],
            "request_sha256": hashlib.sha256(case["request"].encode("utf-8")).hexdigest(),
            "artifact_policy": case["artifact_policy"],
            "expected_extensions": case.get("expected_extensions", []),
            "max_chars": 8000,
            "expected_result": "file" if case["artifact_policy"] == "required" else "no_file" if case["artifact_policy"] == "forbidden" else "review",
        } for case in cases],
    }


def claude_usage_limit(text):
    """관찰된 Claude CLI 한도 메시지 한 줄만 인식한다. 일반 답변의 인용은 제외한다."""
    return bool(re.fullmatch(r"You've hit your (?:\d+-hour )?limit\s*[·-]\s*resets [^\r\n]+", text.strip(), re.IGNORECASE))


def installed_skill_record(platform, workdir, skill):
    """플랫폼이 실제로 읽는 SKILL.md의 sha256과 원본과의 불일치 여부를 반환한다.

    Claude는 `--plugin-dir`의 원본 플러그인 파일을 읽으므로 항상 원본 해시이며 불일치가 없다.
    Codex·Grok은 작업 폴더 사본을 읽으므로 사본 해시를 남기고 원본과 다르거나 사본이 없으면
    불일치로 기록한다. 로드는 이 해시로 보증하지 않으며 모델이 실제로 읽었다는 증거도 아니다.
    """
    source = ROOT / "plugins" / "myway" / "skills" / skill / "SKILL.md"
    base = ".agents/skills" if platform == "codex" else ".grok/skills" if platform == "grok" else None
    installed = source if base is None else (Path(workdir) / base / skill / "SKILL.md")
    try:
        digest = hashlib.sha256(installed.read_bytes()).hexdigest()
    except OSError:
        return None, True
    expected = None if base is None else hashlib.sha256(source.read_bytes()).hexdigest()
    return digest, base is not None and digest != expected


def run_verify_replay(command, cwd, timeout):
    """verify_replay 오라클(셸 명령)을 실행해 (stdout, 오류)를 반환한다. 종료 코드가 0이 아니면 오류다."""
    # 오라클의 시간 초과를 호출자에게 던지지 않는다. 던지면 모델 실행의 시간 초과로 잘못 분류되거나
    # 시간 초과 처리 중에 다시 터져 요약 저장 전에 평가 전체가 끝난다.
    try:
        result = subprocess.run(command, shell=True, cwd=str(cwd), capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        return partial, f"verify_replay oracle timed out after {timeout}s"
    if result.returncode != 0:
        return result.stdout, f"verify_replay oracle failed with exit code {result.returncode}"
    return result.stdout, None


def run_case(case, platform, timeout, auto_select=False, artifact_dir=None, timeout_artifact_dir=None, deadline=None,
             arm="skill"):
    prompt_case = case if artifact_dir else {**case, "artifact_policy": "forbidden"}
    prompt = build_prompt(prompt_case, auto_select=auto_select, platform=platform, arm=arm)
    # 스킬을 싣지 않는 팔만 skills=False를 넘긴다. 그 밖에는 환경 변수 규칙을 그대로 따른다.
    skills = False if arm != "skill" else None
    files = case.get("files")
    if files is not None and platform != "claude":
        raise ValueError("files 사례는 claude에서만 격리해 실행할 수 있습니다")
    isolated = files is not None
    command = platform_command(platform, prompt, skills=skills, artifacts=bool(artifact_dir),
                               **({"isolated": True} if isolated else {}))
    environment = evaluation_environment(platform)
    if environment is not None:
        command[0] = shutil.which(command[0]) or command[0]
    started = time.perf_counter()
    workdir = None
    prepared = started
    process_started = None
    try:
        workdir = prepare_workdir(platform, skills=skills, **({"files": files} if isolated else {}))
        prepared = time.perf_counter()
        installed_skill_sha256, installed_skill_mismatch = (
            (None, False) if skills_off(arm) else installed_skill_record(platform, workdir, case["skill"]))
        if deadline is not None:
            time_left = deadline - time.monotonic()
            if time_left <= 0:
                return {"not_started": True}
            timeout = min(timeout, time_left)
        # 이 디렉터리는 저장소 안에 있다. 상위 지침 탐색과 권한 격리는 별도 검증이 필요하다.
        process_started = time.perf_counter()
        result = process_control.run(
            command,
            cwd=str(workdir),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=environment,
        )
        process_seconds = time.perf_counter() - process_started
        fixtures_changed = [name for name, text in (files or {}).items()
                            if not (workdir / name).is_file() or (workdir / name).read_text(encoding="utf-8") != text]
        raw_events = result.stdout if platform in ("codex", "claude") else ""
        event_types = []
        trace = {"status": "unverified", "reason": "trace unavailable"}
        output = result.stdout.strip()
        provider_error = False
        usage = None
        permission_denials = []
        if platform == "codex":
            observed = codex_jsonl_observation(result.stdout)
            output = observed["final_text"].strip()
            trace = observed["trace"]
            event_types = trace.get("event_types", [])
            usage = observed.get("usage")
            provider_error = observed.get("result_error", False)
            permission_denials = observed.get("permission_denials", [])
        elif platform == "claude":
            observed = claude_jsonl_observation(result.stdout, case["skill"])
            output = observed["final_text"].strip()
            trace = observed["trace"]
            event_types = trace.get("event_types", [])
            provider_error = observed.get("result_error", False)
            usage = observed.get("usage")
            permission_denials = observed.get("permission_denials", [])
        if skills_off(arm):
            trace = {"status": "disabled", "reason": "MYWAY_SKILLS_DISABLE 활성화로 스킬 로드 생략"}
        # 오류 종료의 진단에만 적용한다. 정상 응답은 동일 문구를 인용할 수 있다.
        limit_line = next((line.strip() for line in (output + "\n" + result.stdout + "\n" + result.stderr).splitlines()
                           if claude_usage_limit(line)), None) if platform == "claude" and (result.returncode != 0 or provider_error) else None
        artifacts = []
        artifact_error = None
        office_inspection = []
        replay_output = ""
        if artifact_dir:
            try:
                artifacts = capture_artifacts(workdir, artifact_dir)
                office_inspection = check_office.inspect_office_artifacts(workdir, artifacts)
            except (OSError, ValueError, zipfile.BadZipFile) as exc:
                artifact_error = str(exc)
        if artifact_dir and not artifact_error and case.get("verify_replay"):
            replay_output, replay_error = run_verify_replay(case["verify_replay"], workdir, timeout)
            if replay_error:
                artifact_error = replay_error
        exit_code = result.returncode if not artifact_error and not provider_error else (result.returncode or 1)
        return {
            **arm_verification(platform, arm, raw_events),
            "arm": arm,
            "fixtures_changed": fixtures_changed,
            "exit_code": exit_code,
            "output": output,
            "raw_events": raw_events,
            "selection_trace": trace,
            "installed_skill_sha256": installed_skill_sha256,
            "installed_skill_mismatch": installed_skill_mismatch,
            "event_types": event_types,
            "usage": usage,
            "permission_denials": permission_denials,
            "stderr_tail": (result.stderr.strip() + (f"\n산출물 보존 실패: {artifact_error}" if artifact_error else ""))[-500:],
            "usage_limit": bool(limit_line),
            "usage_limit_message": limit_line,
            "artifacts": artifacts,
            "office_inspection": office_inspection,
            "artifact_error": artifact_error,
            "verify_replay_output": replay_output,
            "seconds": round(time.perf_counter() - started, 1),
            "preparation_seconds": round(prepared - started, 3),
            "process_seconds": round(process_seconds, 3),
            "process_timeout_seconds": timeout,
        }
    except (OSError, ValueError) as exc:
        return {
            "arm": arm,
            "arm_verified": None,
            "init_myway_skills": None,
            "exit_code": None,
            "output": "",
            "raw_events": "",
            "selection_trace": {"status": "unverified", "reason": f"process could not start: {exc}"},
            "event_types": [],
            "usage": None,
            "stderr_tail": f"실행 실패: {exc}",
            "artifact_error": None,
            "artifacts": [],
            "office_inspection": [],
            "seconds": round(time.perf_counter() - started, 1),
            "preparation_seconds": round(prepared - started, 3),
            "process_seconds": round(time.perf_counter() - process_started, 3) if process_started is not None else None,
            "process_timeout_seconds": timeout,
        }
    except subprocess.TimeoutExpired as exc:
        process_seconds = time.perf_counter() - process_started if process_started is not None else None
        def partial_text(value):
            return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else (value or "")

        raw_output = partial_text(exc.stdout)
        observed = (codex_jsonl_observation(raw_output) if platform == "codex" else
                    claude_jsonl_observation(raw_output, case["skill"]) if platform == "claude" else None)
        selection_trace = (observed["trace"] if observed else
                           {"status": "unverified", "reason": "process timed out before trace completion"})
        if skills_off(arm):
            selection_trace = {"status": "disabled", "reason": "MYWAY_SKILLS_DISABLE 활성화로 스킬 로드 생략"}
        installed_skill_sha256, installed_skill_mismatch = (
            (None, False) if skills_off(arm) else installed_skill_record(platform, workdir, case["skill"]))
        artifacts = []
        artifact_error = None
        replay_output = ""
        if artifact_dir or timeout_artifact_dir:
            try:
                artifacts = capture_artifacts(workdir, artifact_dir or timeout_artifact_dir)
            except (OSError, ValueError, zipfile.BadZipFile) as capture_exc:
                artifact_error = str(capture_exc)
        if (artifact_dir or timeout_artifact_dir) and not artifact_error and case.get("verify_replay"):
            replay_output, replay_error = run_verify_replay(case["verify_replay"], workdir, timeout)
            if replay_error:
                artifact_error = replay_error
        return {
            **arm_verification(platform, arm, raw_output),
            "arm": arm,
            "exit_code": None,
            "timed_out": True,
            "output": observed["final_text"].strip() if observed else raw_output,
            "raw_events": raw_output if platform in ("codex", "claude") else "",
            "selection_trace": selection_trace,
            "installed_skill_sha256": installed_skill_sha256,
            "installed_skill_mismatch": installed_skill_mismatch,
            "event_types": observed["trace"].get("event_types", []) if observed else [],
            "usage": observed.get("usage") if observed else None,
            "stderr_tail": (f"timeout after {timeout}s\n" + partial_text(exc.stderr))[-500:],
            "artifact_error": artifact_error,
            "verify_replay_output": replay_output,
            "artifacts": artifacts,
            "office_inspection": [],
            "seconds": round(time.perf_counter() - started, 1),
            "preparation_seconds": round(prepared - started, 3),
            "process_seconds": round(process_seconds, 2) if process_seconds is not None else None,
            "process_timeout_seconds": timeout,
        }
    finally:
        remove_workdir(workdir)


def output_stem(case_id):
    # 짧은 일반 ID는 유지하고 특수·긴 ID는 길이가 일정한 다이제스트로 표현한다.
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                *(f"LPT{i}" for i in range(1, 10))}
    if len(case_id) <= 100 and re.fullmatch(r"[A-Za-z0-9_-]+", case_id) and case_id.upper() not in reserved:
        return case_id
    return "encoded-" + hashlib.sha256(case_id.encode("utf-8")).hexdigest()


def invocation(args):
    """파싱된 인자에서 고정된 순서로 재실행 명령을 만든다. sys.argv 원문을 쓰지 않는다."""
    parts = [sys.executable, str(Path(__file__).resolve())]
    if args.cases:
        parts += ["--cases", args.cases]
    if args.auto_select:
        parts.append("--auto-select")
    parts += ["--platform", args.platform]
    if args.only:
        parts += ["--only"] + list(args.only)
    parts += ["--out", args.out, "--timeout", str(args.timeout), "--repeat", str(args.repeat)]
    if args.max_calls is not None:
        parts += ["--max-calls", str(args.max_calls)]
    if args.max_seconds is not None:
        parts += ["--max-seconds", str(args.max_seconds)]
    if args.dry_run:
        parts.append("--dry-run")
    if args.inspect_artifacts:
        parts.append("--inspect-artifacts")
    if getattr(args, "arm", "skill") != "skill":
        parts += ["--arm", args.arm]
    return parts


def rerun_command(args):
    parts = invocation(args)
    original = Path(args.out).resolve()
    parent = original.parent
    stem = (original.name or "eval") + "-rerun"
    target = parent / stem
    index = 1
    while os.path.lexists(target):
        index += 1
        target = parent / f"{stem}-{index}"
    parts[parts.index("--out") + 1] = str(target)
    return parts


def build_summary_markdown(args, summary_doc):
    """summary.json과 같은 내용을 사람이 읽는 표와 stderr 발췌로 만든다."""
    parts = summary_doc["rerun_command"]
    if os.name == "nt":
        command = "& " + " ".join("'" + part.replace("'", "''") + "'" for part in parts)
        shell = "powershell"
    else:
        command, shell = shlex.join(parts), "sh"
    rows = [f"# 평가 요약 ({summary_doc['mode']})", "",
           f"- 플랫폼: {summary_doc['platform']}",
           f"- 측정 팔: {summary_doc.get('arm', 'skill')}",
           f"- 시작: {summary_doc['started_at']}",
           "", "재실행", "", f"```{shell}", command, "```", "",
           "| 케이스 | 스킬 | 반복 | 실행 | 완료 | 타임아웃 | 미실행 | 자동 통과 |",
           "|---|---|---|---|---|---|---|---|"]
    for item in summary_doc["cases"]:
        rows.append(f"| {item['id']} | {item.get('skill') or '-'} | {item['repeats']} | "
                    f"{item['attempted']} | {item['completed']} | {item['timed_out']} | "
                    f"{item['not_run']} | {item['passed_count']} |")
    tails = [(item["id"], index + 1, run.get("stderr_tail", ""))
            for item in summary_doc["cases"]
            for index, run in enumerate(item["runs"]) if run.get("stderr_tail")]
    if tails:
        rows += ["", "## stderr 발췌"]
        for case_id, index, tail in tails:
            rows += ["", f"### {case_id} (r{index})", "```text", tail, "```"]
    return "\n".join(rows) + "\n"


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="가상 케이스로 실제 모델을 실행하고 검사한다")
    parser.add_argument("--cases", help="일반 평가 케이스 파일")
    parser.add_argument("--partial", action="store_true", help="일부 스킬만 담은 사례 파일을 허용")
    parser.add_argument("--auto-select", action="store_true", help="스킬명을 지정하지 않는 공개 자동 선택 사례 실행")
    parser.add_argument("--platform", choices=["claude", "codex", "grok"], default="claude")
    parser.add_argument("--only", nargs="+", help="일반 모드에서는 스킬, 자동 선택 모드에서는 케이스 ID")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--repeat", type=int, default=1, help="케이스별 반복 실행 횟수")
    parser.add_argument("--max-calls", type=int, help="전체 모델 호출 상한(시간 상한과 함께 지정 가능)")
    parser.add_argument("--max-seconds", type=int, help="호출 시작 및 프로세스 timeout 예산(호출 상한과 함께 지정 가능)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--inspect-artifacts", action="store_true",
                         help="일반 타깃 평가에서 저장소 밖에 보존한 파일을 Office 구조·보안 검사")
    parser.add_argument("--arm", choices=ARMS, default="skill",
                        help="측정 팔: skill=스킬 적용(기본), none=스킬 없음, concise=스킬 없이 '간결하게 답해.'만 추가")
    args = parser.parse_args(argv)
    if args.timeout <= 0 or args.repeat <= 0:
        parser.error("--timeout과 --repeat는 양수여야 합니다")
    if args.timeout > process_control.MAX_TIMEOUT_SECONDS:
        parser.error(f"--timeout은 {process_control.MAX_TIMEOUT_SECONDS}초 이하여야 합니다")
    if args.repeat > process_control.MAX_REPEAT:
        parser.error(f"--repeat는 {process_control.MAX_REPEAT} 이하여야 합니다")
    if args.max_calls is not None and args.max_calls <= 0:
        parser.error("--max-calls는 양수여야 합니다")
    if args.max_seconds is not None and args.max_seconds <= 0:
        parser.error("--max-seconds는 양수여야 합니다")
    if not args.dry_run and args.max_calls is None and args.max_seconds is None:
        parser.error("실제 평가 실행에는 --max-calls 또는 --max-seconds 예산이 필요합니다")

    if args.auto_select and args.inspect_artifacts:
        parser.error("--inspect-artifacts는 일반 --cases 모드에서만 사용할 수 있습니다")
    if args.arm != "skill" and args.auto_select:
        parser.error("--arm은 일반 --cases 모드에서만 사용할 수 있습니다(자동 선택 모드는 스킬 이름이 없다)")
    if args.inspect_artifacts and not args.cases:
        parser.error("--inspect-artifacts는 명시적 --cases 입력이 필요합니다")
    if args.auto_select and args.cases:
        parser.error("--auto-select는 --cases와 함께 사용할 수 없습니다")
    if args.auto_select and args.platform != "codex":
        parser.error("--auto-select는 현재 Codex 전용 작업공간과 workspace-write가 필요합니다")
    auto_select = args.auto_select
    cases_path = DEFAULT_AUTO_CASES if auto_select else (args.cases or DEFAULT_CASES)
    try:
        document = simulate_eval.load_cases(cases_path)
    except ValueError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1
    if auto_select:
        errors = validate_auto_cases(document)
    else:
        errors = simulate_eval.validate(document, **({"require_coverage": False} if args.partial else {}))
    if errors:
        print(f"케이스 검증 실패 {len(errors)}건")
        for error in errors:
            print(" -", error)
        return 1
    cases = document["cases"]
    if args.auto_select and args.only:
        valid_ids = {case["id"] for case in cases}
        unknown_ids = set(args.only) - valid_ids
        if unknown_ids:
            print("오류: 알 수 없는 자동 선택 케이스 ID: " + ", ".join(sorted(unknown_ids)), file=sys.stderr)
            return 1
        cases = [case for case in cases if case["id"] in args.only]
    elif args.only:
        unknown = set(args.only) - {case["skill"] for case in cases}
        if unknown:
            print("오류: 알 수 없는 스킬 선택: " + ", ".join(sorted(unknown)), file=sys.stderr)
            return 1
        cases = [c for c in cases if c["skill"] in args.only]
        if not cases:
            print("실행할 케이스가 없습니다")
            return 1

    if not auto_select and not args.inspect_artifacts and any(case.get("artifact_policy") == "required" for case in cases):
        print("오류: 파일 필수 케이스에는 --inspect-artifacts가 필요합니다", file=sys.stderr)
        return 1

    if args.dry_run:
        for case in cases:
            command = platform_command(args.platform,
                                       build_prompt(case, auto_select=auto_select, platform=args.platform, arm=args.arm),
                                       skills=False if args.arm != "skill" else None,
                                       artifacts=args.inspect_artifacts,
                                       **({"isolated": True} if "files" in case else {}))
            print(f"[dry-run] {case['id']} <- {command[:2]}")
        print(f"케이스 {len(cases)}건 (모델 호출 없음)")
        return 0

    # Include output and manifest preparation in the model-start budget.
    started = time.monotonic()
    started_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    out_dir = Path(args.out)
    repeats = max(1, args.repeat)
    filenames = [f"{output_stem(case['id'])}{f'-r{i + 1}' if repeats > 1 else ''}.md"
                 for case in cases for i in range(repeats)]
    trace_filenames = [name[:-3] + ".trace.jsonl" for name in filenames] if args.platform in ("codex", "claude") else []
    artifact_paths = [out_dir / "artifacts" / f"{output_stem(case['id'])}-r{index + 1}"
                      for case in cases for index in range(repeats)]
    if len({str(path).casefold() for path in artifact_paths}) != len(artifact_paths):
        print("오류: 산출물 경로가 충돌합니다", file=sys.stderr)
        return 1
    if len({name.casefold() for name in filenames}) != len(filenames):
        print("오류: 케이스 결과 파일명이 충돌합니다", file=sys.stderr)
        return 1
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        if any((out_dir / name).exists() or (out_dir / name).is_symlink()
               for name in [*filenames, *trace_filenames, "summary.json", "summary.md"]) or any(
                   path.exists() or path.is_symlink() for path in artifact_paths):
            print("오류: 결과 파일이 이미 있습니다. 빈 출력 디렉터리를 사용하세요", file=sys.stderr)
            return 1
        input_manifest = auto_manifest(cases) if auto_select else simulate_eval.manifest({"cases": cases})
    except (OSError, ValueError) as exc:
        print(f"오류: 결과 준비 실패: {exc}", file=sys.stderr)
        return 1
    summary = []
    failed = 0
    stop_reason = None
    attempted_calls = 0
    print(f"평가기 PID: {os.getpid()} / 결과 경로: {out_dir}", flush=True)
    for case in cases:
        label = case.get("skill", "auto-select")
        print(f"실행: {case['id']} ({label}) x{repeats}")
        runs = []
        for index in range(repeats):
            if not stop_reason and args.max_calls is not None and attempted_calls >= args.max_calls:
                stop_reason = "max_calls"
            if not stop_reason and args.max_seconds is not None and time.monotonic() - started >= args.max_seconds:
                stop_reason = "max_seconds"
            remaining = args.timeout
            if not stop_reason and args.max_seconds is not None:
                budget_left = args.max_seconds - (time.monotonic() - started)
                if budget_left <= 0:
                    stop_reason = "max_seconds"
                else:
                    remaining = min(remaining, budget_left)
            if stop_reason:
                runs.append({"status": "not_run", "exit_code": None, "seconds": None,
                             "checks": None, "passed_auto_checks": None, "stderr_tail": "",
                             "overall_status": "NOT VERIFIED",
                             "followup_status": "NOT VERIFIED" if case.get("requires_followup") else "NOT APPLICABLE",
                             "usage": None,
                             "selection_status": "unverified" if auto_select else None,
                             "artifacts": [], "artifact_error": None})
                continue
            artifact_dir = (out_dir / "artifacts" / f"{output_stem(case['id'])}-r{index + 1}"
                            if auto_select or args.inspect_artifacts else None)
            artifacts_preexisting = bool(artifact_dir and (artifact_dir.exists() or artifact_dir.is_symlink()))
            attempted_calls += 1
            run_extra = {"arm": args.arm} if args.arm != "skill" else {}
            run = run_case(case, args.platform, remaining, auto_select=auto_select,
                           artifact_dir=artifact_dir, **run_extra,
                           timeout_artifact_dir=out_dir / "artifacts" / f"{output_stem(case['id'])}-r{index + 1}",
                           deadline=started + args.max_seconds if args.max_seconds is not None else None)
            if run.get("not_started"):
                attempted_calls -= 1
                stop_reason = "max_seconds"
                runs.append({"status": "not_run", "exit_code": None, "seconds": None,
                             "checks": None, "passed_auto_checks": None, "stderr_tail": "",
                             "overall_status": "NOT VERIFIED",
                             "followup_status": "NOT VERIFIED" if case.get("requires_followup") else "NOT APPLICABLE",
                             "usage": None,
                             "selection_status": "unverified" if auto_select else None,
                             "artifacts": [], "artifact_error": None})
                continue
            limited = bool(run.get("usage_limit", False)) or (args.platform == "claude" and run["exit_code"] != 0 and any(
                claude_usage_limit(line) for line in (run["output"] + "\n" + run["stderr_tail"]).splitlines()))
            if limited:
                stop_reason = "claude_usage_limit"
            elif run.get("permission_denials"):
                stop_reason = f"{args.platform}_permission_denied"
            checks = evaluate_output(run["output"], case) if run["exit_code"] == 0 and not limited else None
            passed = auto_checks_passed(checks)
            artifact_expectation = None
            office_inspection = []
            if auto_select or args.inspect_artifacts:
                if artifacts_preexisting:
                    run["artifact_error"] = "artifact destination existed before this run"
                    run["exit_code"] = run.get("exit_code") or 1
                office_inspection = run.get("office_inspection", [])
                expected_office_files = [artifact for artifact in run.get("artifacts", [])
                                         if Path(artifact["path"]).suffix.lower() in {".pptx", ".docx", ".xlsx"}]
                if expected_office_files and len(office_inspection) != len(expected_office_files):
                    run["artifact_error"] = "Office artifact inspection count mismatch"
                    run["exit_code"] = run.get("exit_code") or 1
                bad_office_files = [item for item in office_inspection if item.get("status") != "PASS"]
                unverified_calculations = [item for item in office_inspection
                                           if item.get("calculation_status") == "NOT VERIFIED"
                                           or item.get("missing_formula_caches")]
                failed_calculations = [item for item in office_inspection
                                       if item.get("calculation_status") == "FAIL"
                                       or item.get("cached_formula_errors")]
                run["office_calculation_unverified"] = unverified_calculations
                run["office_calculation_failures"] = failed_calculations
                run["office_calculation_passes"] = [item for item in office_inspection
                                                    if item.get("calculation_status") == "PASS"]
                if bad_office_files:
                    run["artifact_error"] = "Office artifact structure/security inspection failed"
                    run["office_inspection_error"] = bad_office_files
                    run["exit_code"] = run.get("exit_code") or 1
                if failed_calculations:
                    run["artifact_error"] = "Office formula cached error detected"
                    run["office_calculation_failures"] = failed_calculations
                    run["exit_code"] = run.get("exit_code") or 1
                if "artifact_policy" in case:
                    has_artifact = bool(run.get("artifacts"))
                    policy = case["artifact_policy"]
                    extensions = [Path(item["path"]).suffix.lower() for item in run.get("artifacts", [])]
                    expected_extensions = [ext.lower() for ext in case.get("expected_extensions", [])]
                    artifact_expectation = (
                        policy == "conditional" or
                        (policy == "required" and has_artifact
                         and all(any(ext == expected for ext in extensions) for expected in expected_extensions)) or
                        (policy == "forbidden" and not has_artifact)
                    )
                    if not artifact_expectation or run.get("artifact_error"):
                        passed = False
                elif run.get("artifact_error"):
                    passed = False
            elif "artifact_policy" in case:
                # No artifact observation was requested: never imply that the contract passed.
                passed = None if passed else False
            if passed and not auto_select and not checks["has_content_checks"]:
                passed = None
            if passed and run.get("permission_denials"):
                passed = None
            if (passed and not auto_select and args.platform in ("codex", "claude")
                    and run.get("selection_trace") is not None and not skills_off(args.arm)
                    and (run["selection_trace"].get("status") != "loaded"
                         or case["skill"] not in run["selection_trace"].get("skills", []))):
                passed = None
            if passed and run.get("installed_skill_mismatch"):
                passed = None
            if passed and run.get("arm_verified") is False:
                # init 이벤트의 myway 스킬 유무가 팔과 다르면 그 실행은 이 팔의 측정으로 쓰지 않는다.
                passed = None
            if (run.get("timed_out") and not run.get("artifact_error")
                    and not (case.get("artifact_policy") == "forbidden" and artifact_expectation is False)):
                passed = None
            suffix = f"-r{index + 1}" if repeats > 1 else ""
            try:
                with (out_dir / f"{output_stem(case['id'])}{suffix}.md").open("x", encoding="utf-8") as output_file:
                    output_file.write(run["output"] + "\n")
                trace_filename = None
                trace_hash = None
                if args.platform in ("codex", "claude") and run.get("raw_events"):
                    trace_filename = f"{output_stem(case['id'])}{suffix}.trace.jsonl"
                    trace_bytes = run["raw_events"].encode("utf-8")
                    with (out_dir / trace_filename).open("xb") as trace_file:
                        trace_file.write(trace_bytes)
                    trace_hash = hashlib.sha256(trace_bytes).hexdigest()
            except OSError as exc:
                print(f"오류: 결과 저장 실패: {exc}", file=sys.stderr)
                return 1
            artifact_error = run.get("artifact_error")
            runs.append({
                "status": "timeout" if run.get("timed_out") else
                          "execution_failed" if run["exit_code"] != 0 or limited or artifact_error else "completed",
                "selection_status": "unverified" if auto_select else None,
                "load_trace_status": (run.get("selection_trace", {}).get("status", "unverified")
                                      if args.platform in ("codex", "claude") else None),
                "load_trace_reason": (run.get("selection_trace", {}).get("reason")
                                      if args.platform in ("codex", "claude") else None),
                "event_types": (run.get("event_types", []) if args.platform in ("codex", "claude") else []),
                "usage": run.get("usage"),
                "observed_skill_reads": run.get("selection_trace", {}).get("skills", []),
                "trace_file": trace_filename,
                "trace_sha256": trace_hash,
                "trace_status": (run.get("selection_trace", {}).get("status") if auto_select else None),
                "artifact_expectation_met": artifact_expectation,
                "artifact_count": len(run.get("artifacts", [])),
                "office_inspection": office_inspection if (auto_select or args.inspect_artifacts) else [],
                "office_inspection_error": run.get("office_inspection_error"),
                "office_inspection_requested": bool(auto_select or args.inspect_artifacts),
                "office_calculation_unverified": run.get("office_calculation_unverified", []),
                "office_calculation_failures": run.get("office_calculation_failures", []),
                "office_calculation_passes": run.get("office_calculation_passes", []),
                "office_calculation_status": (
                    "FAIL" if run.get("office_calculation_failures") else
                    "NOT VERIFIED" if run.get("office_calculation_unverified") else
                    "PASS" if run.get("office_calculation_passes") else
                    "NOT APPLICABLE" if auto_select or args.inspect_artifacts else None
                ),
                "office_inspection_status": (
                    "FAIL" if (any(item.get("status") == "FAIL" for item in office_inspection)
                                or bool(run.get("office_calculation_failures")))
                    else "NOT VERIFIED" if (any(item.get("status") == "NOT VERIFIED" for item in office_inspection)
                                             or bool(run.get("office_calculation_unverified")))
                    else "PASS" if office_inspection and all(item.get("status") == "PASS" for item in office_inspection)
                    else "NOT APPLICABLE" if not (auto_select or args.inspect_artifacts) else None
                ),
                "usage_limit_message": run.get("usage_limit_message"),
                "permission_denials": run.get("permission_denials", []),
                "artifacts": run.get("artifacts", []),
                "actual_artifacts": run.get("artifacts", []),
                "artifact_error": run.get("artifact_error"),
                "verify_replay_output": run.get("verify_replay_output", ""),
                "exit_code": run["exit_code"],
                "seconds": run["seconds"],
                "installed_skill_sha256": run.get("installed_skill_sha256"),
                "installed_skill_mismatch": run.get("installed_skill_mismatch"),
                "arm": args.arm,
                "arm_verified": run.get("arm_verified"),
                "init_myway_skills": run.get("init_myway_skills"),
                "preparation_seconds": run.get("preparation_seconds"),
                "process_seconds": run.get("process_seconds"),
                "process_timeout_seconds": run.get("process_timeout_seconds"),
                "checks": checks,
                "passed_auto_checks": passed,
                "overall_status": "FAIL" if passed is False else "NOT VERIFIED",
                "followup_status": "NOT VERIFIED" if case.get("requires_followup") else "NOT APPLICABLE",
                "semantic_quality": "NOT VERIFIED",
                "stderr_tail": run["stderr_tail"] if run["exit_code"] != 0 or artifact_error else "",
            })
            verdict = "AUTO CHECK PASS; QUALITY NOT VERIFIED" if passed is True else "AUTO CHECK NOT VERIFIED" if passed is None else "AUTO CHECK FAIL"
            print(f"  r{index + 1}: {verdict} exit={run['exit_code']} "
                  f"{run['seconds']}s checks={checks}")
        passed_count = sum(1 for run in runs if run["passed_auto_checks"])
        not_run = sum(run["status"] == "not_run" for run in runs)
        auto_passed = (False if any(run["passed_auto_checks"] is False for run in runs) else
                       None if any(run["passed_auto_checks"] is None for run in runs) else
                       None if case.get("requires_followup") else True)
        if auto_passed is not True:
            failed += 1
        summary.append({
            "id": case["id"],
            "skill": case.get("skill"),
            "mode": "auto_select" if auto_select else "targeted",
            "repeats": repeats,
            "attempted": sum(run["status"] != "not_run" for run in runs),
            "completed": sum(run["status"] == "completed" for run in runs),
            "execution_failed": sum(run["status"] == "execution_failed" for run in runs),
            "timed_out": sum(run["status"] == "timeout" for run in runs),
            "not_run": sum(run["status"] == "not_run" for run in runs),
            "passed_count": passed_count,
            "auto_check_pass_rate": (round(passed_count / repeats, 2)
                                     if auto_passed is not None and all(run["passed_auto_checks"] is not None for run in runs)
                                     else None),
            "auto_checks_passed": auto_passed,
            "passed": False if auto_passed is False else None,
            "overall_status": "FAIL" if auto_passed is False else "NOT VERIFIED",
            "runs": runs,
        })

    summary_doc = {
        "schema_version": 5,
        "mode": "auto_select" if auto_select else "targeted",
        "inspect_artifacts": args.inspect_artifacts,
        "platform": args.platform,
        "skills_disabled": skills_off(args.arm),
        "arm": args.arm,
        "arm_instruction": CONCISE_INSTRUCTION if args.arm == "concise" else None,
        "arm_instruction_sha256": arm_instruction_sha256(args.arm),
        "case_file_sha256": hashlib.sha256(Path(cases_path).read_bytes()).hexdigest(),
        "repeat": repeats,
        "timeout": args.timeout,
        "started_at": started_at,
        "stop_reason": stop_reason,
        "budget": {"max_calls": args.max_calls, "max_seconds": args.max_seconds,
                   "attempted_calls": attempted_calls,
                   "elapsed_seconds": round(time.monotonic() - started, 1)},
        "input_manifest": input_manifest,
        "leftover_workdirs": list(LEFTOVER_WORKDIRS),
        "rerun_command": rerun_command(args),
        "original_command": invocation(args),
        "cases": summary,
        "note": "자동 검사는 형식·필수 요소만 본다. 문장 품질과 사실 정확성은 사람이 판정해야 한다. 저장소 내부 작업 공간에서 상위 지침 탐색과 쓰기 격리는 별도 검증이 필요하다.",
    }
    try:
        save_summary(out_dir / "summary.json", summary_doc)
        with new_output(out_dir / "summary.md") as stream:
            stream.write(build_summary_markdown(args, summary_doc).encode("utf-8"))
    except OSError as exc:
        print(f"오류: 요약 저장 실패: {exc}", file=sys.stderr)
        return 1
    total = len(cases) * repeats
    passed = sum(item["passed_count"] for item in summary)
    attempted = sum(item["attempted"] for item in summary)
    print(f"\n결과: 예정 {total}, 시도 {attempted}, 미실행 {total - attempted}, 자동 검사 통과 {passed}. 저장: {out_dir}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
