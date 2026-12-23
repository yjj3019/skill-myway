#!/usr/bin/env python3
"""M-2 컨테이너 채점 래퍼: m2_grade.py를 사례마다 일회용 Podman 컨테이너에서 돌린다.

채점 장비의 별도 비관리자 계정에서 `m2_grade.py`와 같은 폴더에 두고 쓴다(표준 라이브러리만, Python 3.9 이상).
docs/M2-PLAN.md 3절 "컨테이너 채점" 조건을 옵션으로 고정한 것이다. 장비·계정 이름과 이미지 이름은 저장소에 없다.
이미지는 사용자가 정해 `--image`로 넘기며 `이름@sha256:<64자리 16진수>` 다이제스트 형식만 받는다(태그만으로는 거부.
Python 3.9 이상, 출처·라이선스는 사용자가 확인).

고정 옵션: --network=none, --read-only(루트 읽기 전용), --read-only-tmpfs=false(Podman이 읽기 전용 컨테이너에
기본으로 붙이는 /run·/var/tmp 등의 쓰기 tmpfs를 끈다), 쓰기는 --tmpfs로 준 /tmp와 /dev/shm 두 곳(--read-only-tmpfs=false
에서는 Podman의 기본 /dev/shm도 읽기 전용이 되어 multiprocessing의 잠금·큐가 실패할 수 있으므로 64MB tmpfs를 따로
준다. 사용자가 준 /dev/shm 마운트는 Podman의 기본 /dev/shm 마운트를 대신한다), --cap-drop=all,
no-new-privileges,비root 사용자, --passwd=false(`--user` 때문에 Podman이 `/etc/passwd`·`/etc/group`을 만들어
마운트하지 않게 한다), 메모리·CPU·프로세스 수 상한, --pull=never, --rm. SELinux 분리는 끄지 않는다
(`label=disable`을 쓰지 않는다). 입력은 실행마다 만든 임시 준비 폴더에 채점기·산출물 묶음·그 사례의 숨은 시험 폴더를
**복사**하고 권한을 읽기 가능(폴더 755, 파일 644)으로 맞춘 뒤, 그 사본만 `:ro,Z`로 마운트한다(원본에는 Z 재라벨이
닿지 않는다). 준비 폴더는 끝나면 지운다. 심볼릭 링크나 일반 파일이 아닌 항목이 있으면 거부한다.
컨테이너는 커널을 공유하므로 완전한 격리가 아니다.

바깥 시간 제한이 지나면 컨테이너를 이름으로 지운다. 컨테이너 출력은 최소 판정 JSON 한 줄이어야 하고 입력으로 준
사례·팔·반복과 맞아야 한다. 아니면 시험 내용을 내지 않고 status ERROR 판정을 낸다.

사용: python m2_grade_container.py --image 이미지 --bundle 산출물.zip --case-dir 숨은시험루트/사례ID \\
        --case-id 사례ID --arm skill|none --repeat N [--timeout 초] [--out 판정.json]
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m2_grade  # noqa: E402

MEMORY = "512m"
CPUS = "1"
PIDS = 128
TMPFS = "/tmp:rw,size=256m,mode=1777"
SHM_TMPFS = "/dev/shm:rw,size=64m,mode=1777"
USER = "65534:65534"
MARGIN = 30
IMAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:-]{0,254}@sha256:[0-9a-f]{64}$")


def check_image(image):
    """이미지는 `이름@sha256:<64자리>` 다이제스트 형식만 받는다. 어긋나면 ValueError."""
    if type(image) is not str or not IMAGE_RE.fullmatch(image):
        raise ValueError("bad image")
    return image


def _mount_path(path):
    full = Path(path).resolve()
    text = str(full)[len(full.drive):]  # Windows 드라이브 문자(C:)는 검사에서 뺀다
    if any(ch in text for ch in ",:\n\r\0"):
        raise ValueError("bad path")
    return str(full)


def stage_inputs(root, bundle, case_dir):
    """실행마다 만든 준비 폴더(root) 안에 채점기·산출물·숨은 시험 폴더를 복사하고 권한을 읽기 가능으로 맞춘다.

    복사한 세 경로(채점기, 산출물, 사례 폴더)를 돌려준다. 심볼릭 링크·일반 파일이 아닌 항목·너무 많은 파일은 ValueError.
    """
    root = Path(root)
    grader = root / "m2_grade.py"
    shutil.copyfile(HERE / "m2_grade.py", grader)
    grader.chmod(0o644)
    bundle_copy = root / "bundle.zip"
    source = Path(bundle)
    if source.is_symlink() or not source.is_file():
        raise ValueError("bad bundle")
    shutil.copyfile(source, bundle_copy)
    bundle_copy.chmod(0o644)
    case_source = Path(case_dir)
    if case_source.is_symlink() or not case_source.is_dir():
        raise ValueError("bad case")
    case_copy = root / "case"
    case_copy.mkdir()
    case_copy.chmod(0o755)
    count = 0
    for current, dirs, files in os.walk(case_source):
        relative = Path(current).relative_to(case_source)
        for name in dirs:
            if (Path(current) / name).is_symlink():
                raise ValueError("bad case")
            target = case_copy / relative / name
            target.mkdir()
            target.chmod(0o755)
        for name in files:
            item = Path(current) / name
            count += 1
            if count > m2_grade.MAX_FILES or item.is_symlink() or not item.is_file():
                raise ValueError("bad case")
            target = case_copy / relative / name
            shutil.copyfile(item, target)
            target.chmod(0o644)
    return grader, bundle_copy, case_copy


def build_command(podman, image, name, grader, bundle, case_dir, case_id, arm, repeat, timeout):
    """`podman run` 인자 목록을 만든다. 마운트는 준비 폴더의 사본이며 `:ro,Z`다. 경로에 쉼표·콜론이 있으면 거부한다."""
    check_image(image)
    mounts = {"grader": _mount_path(grader), "bundle": _mount_path(bundle), "case": _mount_path(case_dir)}
    return [
        podman, "run", "--rm", "--name", name, "--pull=never",
        "--network=none", "--read-only", "--read-only-tmpfs=false", f"--tmpfs={TMPFS}", f"--tmpfs={SHM_TMPFS}",
        "--cap-drop=all", "--security-opt=no-new-privileges",
        f"--user={USER}", "--passwd=false", f"--memory={MEMORY}", f"--cpus={CPUS}", f"--pids-limit={PIDS}",
        "--env=PYTHONDONTWRITEBYTECODE=1", "--env=TMPDIR=/tmp", "--workdir=/tmp",
        f"--volume={mounts['grader']}:/in/m2_grade.py:ro,Z",
        f"--volume={mounts['bundle']}:/in/bundle.zip:ro,Z",
        f"--volume={mounts['case']}:/in/case:ro,Z",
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
    check_image(image)
    name = "m2grade-" + uuid.uuid4().hex[:12]
    staging = tempfile.mkdtemp(prefix="m2stage-")
    try:
        grader, bundle_copy, case_copy = stage_inputs(staging, bundle, case_dir)
        command = build_command(podman, image, name, grader, bundle_copy, case_copy,
                                case_id, arm, repeat, timeout)
        text = run_container(command, name, podman, timeout + MARGIN, runner)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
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
        if values is None:
            raise ValueError("usage")
        check_image(values["--image"])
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
