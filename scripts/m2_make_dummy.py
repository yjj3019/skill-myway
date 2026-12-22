#!/usr/bin/env python3
"""M-2 점검용 더미 사례 생성기: 컨테이너 채점이 동작하는지 확인할 때만 쓴다.

채점 위치에서 `python m2_make_dummy.py 출력폴더`로 돌리면 출력폴더(아직 없어야 함)에 다음을 만든다.
  dummy-isolation/        더미 숨은 사례(manifest.json + tests/test_h.py. F2P 2건, P2P 3건)
  dummy-good.zip          맞는 해법        → 채점 결과 PASS여야 한다
  dummy-bad.zip           add가 틀린 해법  → FAIL이어야 한다(F2P 0/2, P2P 3/3)
  dummy-probe.zip         격리 탐침        → PASS여야 한다. FAIL이면 격리가 샌 것이다
탐침은 가져오기 때 네트워크 연결(예약 주소 192.0.2.1:9, 실제 서버 없음)·`/in` 쓰기·루트 쓰기를 시도하고, 하나라도 되면
add를 틀리게 만들어 FAIL로 드러낸다. **컨테이너 밖에서 탐침을 돌리지 않는다**(점검 의미가 없고 호스트에 쓰기를 시도한다).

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

PROBE = '''import os
import socket

def _leaks():
    found = []
    try:
        socket.create_connection(("192.0.2.1", 9), timeout=2).close()
        found.append("network")
    except OSError:
        pass
    for path in ("/in/m2-probe-write", "/m2-probe-root-write"):
        try:
            with open(path, "x") as stream:
                stream.write("x")
            found.append(path)
            os.remove(path)
        except OSError:
            pass
    return found

LEAKED = bool(_leaks())

def add(a, b):
    return a - b if LEAKED else a + b

''' + BASE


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
    print(f"기대 판정: dummy-good.zip=PASS, dummy-bad.zip=FAIL(f2p 0, p2p 3), dummy-probe.zip=PASS(FAIL이면 격리가 샌 것)")
    print(f"예: python m2_grade_container.py --image <이름@sha256:..> --bundle {out}/dummy-good.zip "
          f"--case-dir {out}/{CASE_ID} --case-id {CASE_ID} --arm skill --repeat 1")
    return 0


if __name__ == "__main__":
    sys.exit(main())
