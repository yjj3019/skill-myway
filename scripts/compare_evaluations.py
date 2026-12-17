#!/usr/bin/env python3
"""Summarize declared paired judgments without calling models or promoting results."""
import json
import math
import os
import stat
import sys
from collections import Counter

import contract_json

MAX_BYTES = 1024 * 1024
MAX_TRIALS = 10000
CONTEXT_KEYS = ("cases", "rubric", "scorer", "environment")
ADDITIONAL_CONTEXT_KEYS = ("model", "execution_budget", "tool_configuration", "prompt")
VERDICTS = ("PASS", "FAIL", "UNJUDGED", "TIMEOUT", "ERROR", "NOT_RUN")


def _object(value, keys):
    if type(value) is not dict or set(value) != set(keys):
        raise ValueError("bad record shape")


def _label(value):
    return type(value) is str and 0 < len(value) <= 200 and value == value.strip() and not any(ord(c) < 32 for c in value)


def summarize(record, noise_margin=None):
    """Count declared trial pairs; matching declarations do not establish truth."""
    _object(record, ("schema_version", "judgment_source", "context", "planned", "trials"))
    if type(record["schema_version"]) is not int or record["schema_version"] not in (1, 2):
        raise ValueError("unsupported schema")
    version = record["schema_version"]
    context_keys = CONTEXT_KEYS + ADDITIONAL_CONTEXT_KEYS if version == 2 else CONTEXT_KEYS
    if record["judgment_source"] not in ("human", "automatic"):
        raise ValueError("bad judgment source")
    contexts = record["context"]
    _object(contexts, ("baseline", "candidate"))
    for side in ("baseline", "candidate"):
        _object(contexts[side], context_keys)
        for field in context_keys:
            value = contexts[side][field]
            if value is not None and (not _label(value) or value.upper() in ("UNKNOWN", "N/A", "TBD", "NONE")):
                raise ValueError("bad context value")

    plan = record["planned"]
    trials = record["trials"]
    if type(plan) is not list or not 1 <= len(plan) <= MAX_TRIALS or type(trials) is not list:
        raise ValueError("bad trial count")
    expected = set()
    for entry in plan:
        _object(entry, ("case", "repeat"))
        if not _label(entry["case"]) or type(entry["repeat"]) is not int or entry["repeat"] < 1:
            raise ValueError("bad planned key")
        pair = (entry["case"], entry["repeat"])
        if pair in expected:
            raise ValueError("duplicate planned key")
        expected.add(pair)
    counts = {"planned": len(plan), "judged": 0, "incomplete": 0,
              "fail_to_pass": 0, "pass_to_fail": 0, "pass_to_pass": 0, "fail_to_fail": 0}
    case_net = {}  # 사례별 (개선 - 악화) 반복 수. 판정 완료 반복이 하나라도 있는 사례만 든다.
    side_counts = {"baseline": Counter(), "candidate": Counter()}
    seen = set()
    for trial in trials:
        _object(trial, ("case", "repeat", "baseline", "candidate"))
        if not _label(trial["case"]) or type(trial["repeat"]) is not int or trial["repeat"] < 1:
            raise ValueError("bad trial key")
        key = (trial["case"], trial["repeat"])
        if key in seen:
            raise ValueError("duplicate trial key")
        if key not in expected:
            raise ValueError("unplanned trial")
        seen.add(key)
        for side in ("baseline", "candidate"):
            if type(trial[side]) is not str or trial[side] not in VERDICTS:
                raise ValueError("bad verdict")
            side_counts[side][trial[side]] += 1
        left, right = trial["baseline"], trial["candidate"]
        if left in ("PASS", "FAIL") and right in ("PASS", "FAIL"):
            counts["judged"] += 1
            counts[f"{left.lower()}_to_{right.lower()}"] += 1
            case_net[trial["case"]] = case_net.get(trial["case"], 0) + (left == "FAIL" and right == "PASS") - (left == "PASS" and right == "FAIL")
        else:
            counts["incomplete"] += 1

    if seen != expected:
        raise ValueError("missing planned trial")

    missing = [field for field in context_keys if any(contexts[side][field] is None for side in ("baseline", "candidate"))]
    if version == 1:
        missing.extend(ADDITIONAL_CONTEXT_KEYS)
    different = [field for field in context_keys if all(contexts[side][field] is not None for side in ("baseline", "candidate"))
                 and contexts["baseline"][field] != contexts["candidate"][field]]
    return {"schema_version": version, "judgment_source": record["judgment_source"],
            "context_status": "UNVERIFIED" if missing or different else "DECLARED_MATCH",
            "missing_context": missing, "different_context": different, "pairs": counts,
            "status_counts": {side: {status: side_counts[side][status] for status in VERDICTS}
                              for side in ("baseline", "candidate")},
            "statistics": statistics(counts, noise_margin, case_votes(case_net)),
            "note": "Counts summarize declarations only; evidence, independence and quality are not verified."}


def wilson(successes, total, z=1.96):
    """Wilson 95% 신뢰구간(비율). 판정 완료 표본이 0이면 None."""
    if total <= 0:
        return None
    p = successes / total
    denom = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def sign_test_p(better, worse):
    """짝을 이룬 개선·악화 수에 대한 양쪽 정확 부호검정 p값. 동률은 빼고 센다."""
    n = better + worse
    if n == 0:
        return None
    k = min(better, worse)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return round(min(1.0, 2 * tail), 6)


def case_votes(case_net):
    """사례별 순개선 수(개선 - 악화 반복 수)를 사례 1표로 접는다. 0이면 동률이라 부호검정에서 뺀다."""
    better = sum(1 for net in case_net.values() if net > 0)
    worse = sum(1 for net in case_net.values() if net < 0)
    return {"judged": len(case_net), "better": better, "worse": worse, "tied": len(case_net) - better - worse}


def min_cases_for_significance(alpha=0.05):
    """모든 사례가 한 방향이어도 양쪽 부호검정이 alpha 미만에 도달하는 가장 작은 사례 수."""
    n = 1
    while sign_test_p(n, 0) >= alpha:
        n += 1
    return n


def statistics(counts, noise_margin, votes):
    """불확실성 요약. 판정 단위는 사례다. 같은 사례의 반복은 독립 표본이 아니므로 사례 1표로 접어 센다(D-084).

    쌍 수준 집계(counts)는 설명용이다. 같은 검사를 만든 쪽이 정한 사례라 모집단으로의 일반화는 주장하지 않는다.
    noise_margin이 None이면 같은 팔을 반복 실행한 변동(A/A)이 없다는 뜻이고, 이때 차이가 작으면 판정하지 않는다.
    """
    better, worse = votes["better"], votes["worse"]
    judged_cases = votes["judged"]
    judged = counts["judged"]
    needed = min_cases_for_significance()
    base_pass = counts["pass_to_pass"] + counts["pass_to_fail"]
    cand_pass = counts["pass_to_pass"] + counts["fail_to_pass"]
    pair_net = (counts["fail_to_pass"] - counts["pass_to_fail"]) / judged if judged else None
    net = (better - worse) / judged_cases if judged_cases else None
    p_value = sign_test_p(better, worse)
    if judged == 0:
        verdict = "NO_JUDGED_PAIRS"
    elif judged_cases < needed:
        verdict = "INCONCLUSIVE_UNDERPOWERED"  # 사례가 이만큼 적으면 모두 개선돼도 유의할 수 없다
    elif p_value is not None and p_value >= 0.05:
        verdict = "INCONCLUSIVE"  # 차이가 우연과 구별되지 않는다
    elif noise_margin is None:
        verdict = "INCONCLUSIVE_NO_NOISE_BASELINE"  # 유의해 보여도 A/A 변동 측정이 없으면 단정하지 않는다
    elif net is not None and abs(net) <= noise_margin:
        verdict = "INCONCLUSIVE"
    else:
        verdict = "IMPROVED" if net > 0 else "WORSENED"
    return {"unit": "case", "cases": dict(votes), "min_cases_for_significance": needed,
            "net_improvement_ratio": None if pair_net is None else round(pair_net, 4),
            "case_net_improvement_ratio": None if net is None else round(net, 4),
            "sign_test_p_two_sided": p_value,
            "wilson95_baseline_pass": wilson(base_pass, judged), "wilson95_candidate_pass": wilson(cand_pass, judged),
            "noise_margin": noise_margin, "statistical_verdict": verdict,
            "note": "Verdict counts one vote per case (repeats of a case are not independent). Pair-level ratios and Wilson intervals are descriptive only and treat repeats as independent. Verdict is advisory and never promotes a result."}


def read_record(path):
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("not a regular file")
        with os.fdopen(fd, "rb") as file:
            fd = -1
            data = file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("input too large")
        return contract_json.loads(data.decode("utf-8"))
    finally:
        if fd != -1:
            os.close(fd)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    margin = None
    if len(args) == 3 and args[1] == "--noise-margin":
        try:
            margin = float(args[2])
        except ValueError:
            margin = -1.0
        if not 0.0 <= margin <= 1.0:
            print("--noise-margin must be a number from 0 to 1", file=sys.stderr)
            return 2
        args = args[:1]
    if len(args) != 1:
        print("Usage: compare_evaluations.py RECORD.json [--noise-margin 0..1]", file=sys.stderr)
        return 2
    try:
        report = summarize(read_record(args[0]), margin)
    except (OSError, ValueError, UnicodeError, RecursionError):
        print("Invalid or unreadable comparison record", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
