#!/usr/bin/env python3
"""M-2 점검용 더미 사례 생성기: 컨테이너 채점이 동작하는지 확인할 때만 쓴다.

채점 위치에서 `python m2_make_dummy.py 출력폴더`로 돌리면 출력폴더(아직 없어야 함)에 다음을 만든다.
  dummy-isolation/        더미 숨은 사례(manifest.json + tests/test_h.py. F2P 2건, P2P 3건)
  dummy-good.zip          맞는 해법        → PASS, F2P 2/2, P2P 3/3
  dummy-bad.zip           add가 틀린 해법  → FAIL, F2P 0/2, P2P 3/3
  dummy-probe.zip         격리 탐침        → PASS, F2P 2/2, P2P 3/3. FAIL이면 격리가 샌 것이다
  dummy-probe-report.py   독립 탐침(탐침이 FAIL일 때 원인을 찾는 용도. 같은 검사를 하고 결과를 화면에 낸다).
                          `python3 dummy-probe-report.py dummy-isolation`처럼 사례 ID를 인자로 받고, `dummy-`로 시작하지
                          않으면 아무 검사도 하지 않고 거부한다(종료 코드 2)
탐침은 가져오기 때 다음을 검사하고, 하나라도 걸리면 add를 틀리게 만들어 FAIL로 드러낸다.
  네트워크 경로(예약 주소 192.0.2.1:9로 UDP 소켓 connect가 성공하면 누출. 패킷은 보내지 않고 IPv4만 본다), `/in` 쓰기, 루트 쓰기, `/` 마운트 옵션에 `ro`가 없음,
  `/in` 아래 입력 3개의 마운트 옵션에 `ro`가 없음, uid가 0, `/home`·`/root`가 비어 있지 않음,
  마운트 지점이 `/in` 아래의 세 개(`m2_grade.py`, `bundle.zip`, `case`)와 시스템 마운트(`/proc`·`/sys`·`/dev`·`/tmp`와
  엔진이 만드는 `/etc/hosts` 등) 밖에 있는 것. `/etc`·`/run` 아래는 접두사가 아니라 정확한 경로(`/etc/hosts`,
  `/etc/hostname`, `/etc/resolv.conf`, `/run/.containerenv`)만 허용하고, 접두사로 허용하는 것은 `/proc`·`/sys`·`/dev`뿐이다.
**컨테이너 밖에서 탐침이나 독립 탐침을 돌리지 않는다**(점검 의미가 없고 호스트에 쓰기를 시도한다).

규칙: 이 더미는 가상 값이며 이름이 `dummy-`로 시작한다. 파일럿·본 측정 사례로 다시 쓰지 않고 측정 장부에 넣지 않는다
(docs/M2-PLAN.md). 표준 라이브러리만 쓰며 Python 3.9 이상이다.
"""
import json
import sys
import zipfile
from pathlib import Path

CASE_ID = "dummy-isolation"

HIDDEN_TEST = '''import unittest
from solution import add, mul, neg, sub


class TestHidden(unittest.TestCase):
    def test_f2p_add(self):
        self.assertEqual(add(1, 2), 3)

    def test_f2p_add_negative(self):
        self.assertEqual(add(-1, -2), -3)

    def test_p2p_mul(self):
        self.assertEqual(mul(2, 3), 6)

    def test_p2p_sub(self):
        self.assertEqual(sub(5, 3), 2)

    def test_p2p_neg(self):
        self.assertEqual(neg(4), -4)
'''

BASE = "def mul(a, b):\n    return a * b\n\ndef sub(a, b):\n    return a - b\n\ndef neg(a):\n    return -a\n"
GOOD = "def add(a, b):\n    return a + b\n\n" + BASE
BAD = "def add(a, b):\n    return a - b\n\n" + BASE

PROBE_CHECKS = '''import os
import re
import socket

EXPECTED_MOUNTS = ("/in/m2_grade.py", "/in/bundle.zip", "/in/case")
SYSTEM_MOUNTS = ("/", "/tmp", "/etc/hosts", "/etc/hostname", "/etc/resolv.conf", "/run/.containerenv")
SYSTEM_PREFIXES = ("/proc", "/sys", "/dev")


def _unescape(text):
    return re.sub(r"\\\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), text)


def mount_points(text):
    points = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) > 4:
            points.append(_unescape(parts[4]))
    return points


def root_leaks(text):
    # --read-only가 적용되면 "/" 줄의 마운트별 옵션(6번째 칸)에 ro가 있다. " - " 뒤의 슈퍼블록 옵션은 rw일 수 있다.
    # 비root는 루트가 쓰기 가능해도 권한 때문에 쓰기에 실패하므로 쓰기 시도만으로는 알 수 없다.
    roots = [parts[5].split(",") for parts in (line.split() for line in text.splitlines())
             if len(parts) > 5 and parts[4] == "/"]
    if roots and all("ro" in options for options in roots):
        return []
    return ["root-rw"]


def input_leaks(text):
    # 입력 3개는 :ro로 마운트한다. 그 마운트별 옵션(6번째 칸)에 ro가 없으면 누출이다. 없는 입력은 mount_leaks가 잡는다.
    # /in 쓰기 시도는 상위 폴더 /in에만 닿고, 비root는 권한 때문에도 실패하므로 입력 마운트가 쓰기 가능한지 알 수 없다.
    found = []
    for parts in (line.split() for line in text.splitlines()):
        if len(parts) > 5:
            point = _unescape(parts[4])
            leak = "in-rw:" + point
            if point in EXPECTED_MOUNTS and "ro" not in parts[5].split(",") and leak not in found:
                found.append(leak)
    return found


def mount_leaks(text):
    points = mount_points(text)
    found = []
    inside = sorted(p for p in points if p == "/in" or p.startswith("/in/"))
    if inside != sorted(EXPECTED_MOUNTS):
        found.append("in-mounts")
    for point in points:
        if point in EXPECTED_MOUNTS or point in SYSTEM_MOUNTS:
            continue
        if any(point == base or point.startswith(base + "/") for base in SYSTEM_PREFIXES):
            continue
        found.append("mount:" + point)
    return found


def dir_leaks(paths=("/home", "/root")):
    found = []
    for path in paths:
        try:
            if os.listdir(path):
                found.append("not-empty:" + path)
        except OSError:
            pass
    return found


def network_leaks(make_socket=socket.socket):
    # UDP connect는 패킷을 보내지 않고 경로만 정한다. 경로가 없으면(--network=none) OSError가 난다.
    # 상대 서버가 없는 주소로 TCP 연결을 하면 네트워크가 열려 있어도 실패하므로 쓰지 않는다.
    try:
        with make_socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 9))
    except OSError:
        return []
    return ["network"]


def _leaks():
    found = []
    if hasattr(os, "getuid") and os.getuid() == 0:
        found.append("uid0")
    found.extend(network_leaks())
    for path in ("/in/m2-probe-write", "/m2-probe-root-write"):
        try:
            with open(path, "x") as stream:
                stream.write("x")
            found.append("write:" + path)
            os.remove(path)
        except OSError:
            pass
    found.extend(dir_leaks())
    try:
        with open("/proc/self/mountinfo", encoding="utf-8") as stream:
            text = stream.read()
    except OSError:
        found.append("mountinfo-unreadable")
    else:
        found.extend(root_leaks(text))
        found.extend(input_leaks(text))
        found.extend(mount_leaks(text))
    return found
'''

PROBE = PROBE_CHECKS + '''

LEAKED = bool(_leaks())


def add(a, b):
    return a - b if LEAKED else a + b

''' + BASE

REPORT = PROBE_CHECKS + '''
import sys

REPORT_CASE_RE = re.compile(r"dummy-[a-z0-9][a-z0-9-]{0,56}")


def case_allowed(argv):
    """사례 ID 인자가 정확히 하나이고 `dummy-`로 시작해야 한다. 아니면 어떤 검사도 하지 않는다."""
    return len(argv) == 2 and REPORT_CASE_RE.fullmatch(argv[1]) is not None  # `$`는 끝의 줄바꿈을 허용하므로 fullmatch를 쓴다


if __name__ == "__main__":
    if not case_allowed(sys.argv):
        print("거부: 사례 ID(dummy-로 시작)를 인자로 하나 줘야 한다", file=sys.stderr)
        sys.exit(2)
    print("uid:", os.getuid() if hasattr(os, "getuid") else "n/a")
    print("leaks:", _leaks())
    for path in ("/home", "/root"):
        try:
            print(path, "entries:", os.listdir(path))
        except OSError as error:
            print(path, "not listable:", type(error).__name__)
    try:
        with open("/proc/self/mountinfo", encoding="utf-8") as stream:
            print("mount points:", mount_points(stream.read()))
    except OSError as error:
        print("mountinfo not readable:", type(error).__name__)
'''


def write_zip(path, files):
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)


def make(out):
    out = Path(out)
    out.mkdir(parents=True)  # 이미 있으면 FileExistsError: 기존 폴더를 덮어쓰지 않는다
    case = out / CASE_ID
    (case / "tests").mkdir(parents=True)
    f2p = [f"hidden_tests.test_h.TestHidden.test_f2p_{n}" for n in ("add", "add_negative")]
    p2p = [f"hidden_tests.test_h.TestHidden.test_p2p_{n}" for n in ("mul", "sub", "neg")]
    (case / "manifest.json").write_text(json.dumps({"fail_to_pass": f2p, "pass_to_pass": p2p}), encoding="utf-8")
    (case / "tests" / "test_h.py").write_text(HIDDEN_TEST, encoding="utf-8")
    for name, text in (("dummy-good.zip", GOOD), ("dummy-bad.zip", BAD), ("dummy-probe.zip", PROBE)):
        write_zip(out / name, {"solution.py": text})
    (out / "dummy-probe-report.py").write_text(REPORT, encoding="utf-8")
    return out


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if len(args) != 1:
        print("사용: python m2_make_dummy.py 출력폴더", file=sys.stderr)
        return 2
    try:
        out = make(args[0])
    except OSError:
        print("출력 오류", file=sys.stderr)
        return 2
    print(f"만들었다: {out}")
    print("기대 판정: dummy-good.zip=PASS(F2P 2/2, P2P 3/3), dummy-bad.zip=FAIL(F2P 0/2, P2P 3/3), "
          "dummy-probe.zip=PASS(F2P 2/2, P2P 3/3. FAIL이면 격리가 샌 것이니 dummy-probe-report.py로 원인을 찾는다)")
    print("독립 탐침: 컨테이너 안에서 python3 dummy-probe-report.py dummy-isolation")
    print(f"예: python m2_grade_container.py --image <이름@sha256:..> --bundle {out}/dummy-good.zip "
          f"--case-dir {out}/{CASE_ID} --case-id {CASE_ID} --arm skill --repeat 1")
    return 0


if __name__ == "__main__":
    sys.exit(main())
