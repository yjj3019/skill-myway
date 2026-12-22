#!/usr/bin/env python3
"""M-2 컨테이너 채점 래퍼: m2_grade.py를 사례마다 일회용 Podman 컨테이너에서 돌린다.

채점 장비의 별도 비관리자 계정에서 `m2_grade.py`와 같은 폴더에 두고 쓴다(표준 라이브러리만, Python 3.9 이상).
docs/M2-PLAN.md 3절 "컨테이너 채점" 조건을 옵션으로 고정한 것이다. 장비·계정 이름과 이미지 이름은 저장소에 없다.
이미지는 사용자가 정해 `--image`로 넘긴다(Python 3.9 이상, 출처·라이선스는 사용자가 확인).

고정 옵션: --network=none, --read-only(루트 읽기 전용), 쓰기는 --tmpfs /tmp 한 곳, --cap-drop=all,
no-new-privileges, 비root 사용자, 메모리·CPU·프로세스 수 상한, --pull=never, --rm, 입력은 모두 읽기 전용 마운트
(채점기 한 개, 산출물 묶음 한 개, 그 사례의 숨은 시험 폴더 한 개). 컨테이너는 커널을 공유하므로 완전한 격리가 아니다.

바깥 시간 제한이 지나면 컨테이너를 이름으로 지운다. 컨테이너 출력은 최소 판정 JSON 한 줄이어야 하고 입력으로 준
사례·팔·반복과 맞아야 한다. 아니면 시험 내용을 내지 않고 status ERROR 판정을 낸다.

사용: python m2_grade_container.py --image 이미지 --bundle 산출물.zip --case-dir 숨은시험루트/사례ID \\
        --case-id 사례ID --arm skill|none --repeat N [--timeout 초] [--out 판정.json]
"""
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m2_grade  # noqa: E402

MEMORY = "512m"
CPUS = "1"
PIDS = 128
TMPFS = "/tmp:rw,size=256m,mode=1777"
USER = "65534:65534"
MARGIN = 30


def build_command(podman, image, name, bundle, case_dir, case_id, arm, repeat, timeout):
    """`podman run` 인자 목록을 만든다. 마운트는 읽기 전용이며 경로에 쉼표·콜론이 있으면 거부한다."""
    sources = {"grader": HERE / "m2_grade.py", "bundle": Path(bundle), "case": Path(case_dir)}
    resolved = {}
    for key, path in sources.items():
        full = path.resolve()
        text = str(full)[len(full.drive):]  # Windows 드라이브 문자(C:)는 검사에서 뺀다
        if any(ch in text for ch in ",:\n\r\0"):
            raise ValueError("bad path")
        resolved[key] = text
    return [
        podman, "run", "--rm", "--name", name, "--pull=never",
        "--network=none", "--read-only", f"--tmpfs={TMPFS}",
        "--cap-drop=all", "--security-opt=no-new-privileges",
        f"--user={USER}", f"--memory={MEMORY}", f"--cpus={CPUS}", f"--pids-limit={PIDS}",
        "--env=PYTHONDONTWRITEBYTECODE=1", "--env=TMPDIR=/tmp", "--workdir=/tmp",
        f"--volume={resolved['grader']}:/in/m2_grade.py:ro",
        f"--volume={resolved['bundle']}:/in/bundle.zip:ro",
        f"--volume={resolved['case']}:/in/case:ro",
        image, "python3", "-I", "/in/m2_grade.py",
        "--bundle", "/in/bundle.zip", "--case-dir", "/in/case",
        "--case-id", case_id, "--arm", arm, "--repeat", str(repeat), "--timeout", str(timeout),
    ]


def _error_verdict(case_id, arm, repeat, status="ERROR"):
    return {"case_id": case_id, "arm": arm, "repeat": repeat,
            "f2p_passed": 0, "p2p_passed": 0, "status": status}


def run_container(command, name, podman, outer_timeout, runner=subprocess.run):
    """컨테이너를 돌려 표준 출력 문자열을 돌려준다. 시간 초과·실행 실패면 None(컨테이너는 지운다)."""
    try:
        done = runner(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                      timeout=outer_timeout)
    except subprocess.TimeoutExpired:
        _remove(podman, name, runner)
        return None
    except OSError:
        return None
    if done.returncode != 0:
        _remove(podman, name, runner)
        return None
    return done.stdout.decode("utf-8", "replace")


def _remove(podman, name, runner):
    try:
        runner([podman, "rm", "-f", name], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
               stderr=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.SubprocessError):
        pass


def parse_output(text, case_id, arm, repeat):
    """컨테이너 출력이 입력과 맞는 최소 판정 한 줄이면 그 판정, 아니면 ERROR 판정."""
    fallback = _error_verdict(case_id, arm, repeat)
    if text is None:
        return fallback
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) != 1:
        return fallback
    try:
        verdict = m2_grade.validate_verdict(json.loads(lines[0]))
    except (ValueError, TypeError):
        return fallback
    if (verdict["case_id"], verdict["arm"], verdict["repeat"]) != (case_id, arm, repeat):
        return fallback
    return verdict


def grade_in_container(image, bundle, case_dir, case_id, arm, repeat, timeout=m2_grade.DEFAULT_TIMEOUT,
                       podman="podman", runner=subprocess.run):
    name = "m2grade-" + uuid.uuid4().hex[:12]
    command = build_command(podman, image, name, bundle, case_dir, case_id, arm, repeat, timeout)
    text = run_container(command, name, podman, timeout + MARGIN, runner)
    return parse_output(text, case_id, arm, repeat)


def _parse(argv):
    names = {"--image", "--bundle", "--case-dir", "--case-id", "--arm", "--repeat", "--timeout", "--out"}
    values = {}
    items = list(argv)
    while items:
        name = items.pop(0)
        if name not in names or not items or name in values:
            return None
        values[name] = items.pop(0)
    if not {"--image", "--bundle", "--case-dir", "--case-id", "--arm", "--repeat"} <= set(values):
        return None
    return values


def main(argv=None, runner=subprocess.run):
    values = _parse(sys.argv[1:] if argv is None else argv)
    try:
        if values is None or not values["--image"] or values["--image"].startswith("-"):
            raise ValueError("usage")
        timeout = int(values.get("--timeout", m2_grade.DEFAULT_TIMEOUT))
        if not 1 <= timeout <= m2_grade.MAX_TIMEOUT:
            raise ValueError("usage")
        shape = _error_verdict(values["--case-id"], values["--arm"], int(values["--repeat"]))
        m2_grade.validate_verdict(shape)
        if not (Path(values["--bundle"]).is_file() and Path(values["--case-dir"]).is_dir()):
            raise ValueError("usage")
    except (ValueError, TypeError):
        print("입력 오류", file=sys.stderr)
        return 2
    try:
        verdict = grade_in_container(values["--image"], values["--bundle"], values["--case-dir"],
                                     shape["case_id"], shape["arm"], shape["repeat"], timeout,
                                     runner=runner)
    except ValueError:
        verdict = _error_verdict(shape["case_id"], shape["arm"], shape["repeat"])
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
