import ast
import contextlib
import errno
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import m2_grade  # noqa: E402
import m2_make_dummy as md  # noqa: E402


class FakeSocket:
    """소켓 생성기와 소켓을 겸하는 대역. 실제 네트워크를 쓰지 않는다."""

    def __init__(self, error=None):
        self.error, self.calls, self.closed = error, [], False

    def __call__(self, family, kind):
        self.calls.append(("socket", family, kind))
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.closed = True
        return False

    def connect(self, address):
        self.calls.append(("connect", address))
        if self.error:
            raise self.error


class DummyCaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "dummies"
        md.make(self.out)
        self.case = self.out / md.CASE_ID

    def grade(self, name):
        return m2_grade.grade(self.out / name, self.case)

    def test_names_start_with_dummy_and_case_id_is_valid(self):
        self.assertTrue(md.CASE_ID.startswith("dummy-"))
        self.assertTrue(m2_grade.CASE_ID_RE.match(md.CASE_ID))
        for path in self.out.iterdir():
            self.assertTrue(path.name.startswith("dummy-"), path.name)

    def test_manifest_has_two_f2p_and_three_p2p(self):
        manifest = json.loads((self.case / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((len(manifest["fail_to_pass"]), len(manifest["pass_to_pass"])), (2, 3))

    def test_good_bundle_passes_and_bad_bundle_fails_on_f2p_only(self):
        self.assertEqual(self.grade("dummy-good.zip"), ("PASS", 2, 3))
        self.assertEqual(self.grade("dummy-bad.zip"), ("FAIL", 0, 3))

    def test_probe_bundle_checks_network_writes_uid_homes_and_mounts_and_flips_add_on_leak(self):
        with zipfile.ZipFile(self.out / "dummy-probe.zip") as archive:
            text = archive.read("solution.py").decode("utf-8")
        for needle in ("192.0.2.1", "/in/m2-probe-write", "/m2-probe-root-write", "os.getuid() == 0",
                       '("/home", "/root")', "/proc/self/mountinfo", "a - b if LEAKED"):
            self.assertIn(needle, text)

    def test_probe_and_report_share_the_same_checks_and_parse_as_python_39(self):
        report = (self.out / "dummy-probe-report.py").read_text(encoding="utf-8")
        self.assertTrue(report.startswith(md.PROBE_CHECKS))
        self.assertIn("print(\"leaks:\", _leaks())", report)
        for source in (md.PROBE, report):
            ast.parse(source, feature_version=(3, 9))

    def report_namespace(self):
        namespace = {"__name__": "report_test"}  # __main__이 아니므로 검사를 돌리지 않고 함수만 정의된다
        exec((self.out / "dummy-probe-report.py").read_text(encoding="utf-8"), namespace)
        return namespace

    def test_report_accepts_only_one_dummy_case_id(self):
        allowed = self.report_namespace()["case_allowed"]
        self.assertTrue(allowed(["r.py", "dummy-isolation"]))
        self.assertTrue(allowed(["r.py", "dummy-a"]))
        for argv in (["r.py"], ["r.py", ""], ["r.py", "isolation"], ["r.py", "real-case-1"], ["r.py", "Dummy-a"],
                     ["r.py", "dummy-"], ["r.py", "dummy--a x"], ["r.py", "dummy-a\n"], ["r.py", "xdummy-a"],
                     ["r.py", "dummy-a", "extra"], ["r.py", "dummy-" + "a" * 60], ["r.py", "dummy-../etc"]):
            self.assertFalse(allowed(argv), argv)

    def test_report_script_refuses_without_running_any_check(self):
        script = str(self.out / "dummy-probe-report.py")
        for args in ([], ["real-case-1"], ["isolation"], ["dummy-a", "dummy-b"]):
            # 자식의 출력 인코딩을 고정한다(Windows 3.9~3.12는 기본이 cp949라 한글 메시지가 깨져 읽힌다)
            done = subprocess.run([sys.executable, script, *args], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=60,
                                  env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            self.assertEqual(done.returncode, 2, args)
            self.assertEqual(done.stdout, "", args)  # 검사 결과(uid:, leaks:)가 나오지 않는다
            self.assertIn("거부", done.stderr)
            self.assertFalse(Path("/m2-probe-root-write").exists())

    def checks(self):
        namespace = {}
        exec(md.PROBE_CHECKS, namespace)  # 함수 정의만 있고 부작용이 없다
        return namespace

    def test_network_check_reports_a_leak_when_a_route_exists(self):
        sock = FakeSocket()
        self.assertEqual(self.checks()["network_leaks"](sock), ["network"])
        # TCP(SOCK_STREAM)는 서버 없는 주소에서 항상 실패하므로 UDP여야 한다
        self.assertEqual(sock.calls, [("socket", socket.AF_INET, socket.SOCK_DGRAM), ("connect", ("192.0.2.1", 9))])
        self.assertTrue(sock.closed)

    def test_network_check_is_clean_when_there_is_no_route(self):
        sock = FakeSocket(OSError(errno.ENETUNREACH, "unreachable"))
        self.assertEqual(self.checks()["network_leaks"](sock), [])
        self.assertTrue(sock.closed)

    def test_network_leak_reaches_the_probe_verdict(self):
        def refuse(*args, **kwargs):
            raise OSError("host files are not touched in this test")

        namespace = self.checks()
        # _leaks는 쓰기를 시도하므로 open을 막고 다른 검사는 비운다(시험이 호스트 루트에 쓰지 않게)
        namespace.update(open=refuse, os=types.SimpleNamespace(), dir_leaks=lambda: [],
                         network_leaks=lambda: ["network"])
        self.assertEqual(namespace["_leaks"](), ["network", "mountinfo-unreadable"])

    MOUNTINFO = (
        "1 0 0:1 / / ro,relatime - overlay overlay rw\n2 1 0:2 / /proc rw - proc proc rw\n"
        "3 1 0:3 / /dev rw - tmpfs tmpfs rw\n4 1 0:4 / /dev/pts rw - devpts devpts rw\n"
        "5 1 0:5 / /tmp rw - tmpfs tmpfs rw\n6 1 8:1 /a /in/m2_grade.py ro - xfs /dev/x ro\n"
        "7 1 8:1 /b /in/bundle.zip ro - xfs /dev/x ro\n8 1 8:1 /c /in/case ro - xfs /dev/x ro\n"
        "9 1 8:1 /h /etc/hosts ro - xfs /dev/x ro\n10 1 8:1 /r /etc/resolv.conf ro - xfs /dev/x ro\n")

    def test_exactly_three_input_mounts_and_system_mounts_are_clean(self):
        self.assertEqual(self.checks()["mount_leaks"](self.MOUNTINFO), [])

    def test_root_mount_without_ro_is_a_leak(self):
        leak = self.checks()["root_leaks"]
        root = "/ / ro,relatime - overlay overlay rw"
        self.assertEqual(leak(self.MOUNTINFO), [])  # 슈퍼블록 옵션이 rw여도 마운트별 옵션이 ro면 정상
        for line in ("/ / rw,relatime - overlay overlay rw", "/ / rw - overlay overlay ro",
                     "/ / rw,errors=remount-ro - overlay overlay rw"):
            self.assertEqual(leak(self.MOUNTINFO.replace(root, line)), ["root-rw"], line)
        self.assertEqual(leak(self.MOUNTINFO.replace(root, "/ /other ro - overlay overlay rw")), ["root-rw"])
        self.assertEqual(leak(self.MOUNTINFO + "11 1 0:9 / / rw - tmpfs tmpfs rw\n"), ["root-rw"])

    def probe_leaks(self, mountinfo):
        def fake_open(path, *args, **kwargs):
            if path == "/proc/self/mountinfo":
                return io.StringIO(mountinfo)
            raise OSError("host files are not touched in this test")  # 쓰기 시도는 비root처럼 실패한다

        namespace = self.checks()
        namespace.update(open=fake_open, os=types.SimpleNamespace(), dir_leaks=lambda: [],
                         network_leaks=lambda: [])
        return namespace["_leaks"]()

    def test_writable_root_reaches_the_probe_verdict(self):
        self.assertEqual(self.probe_leaks(self.MOUNTINFO), [])
        self.assertEqual(self.probe_leaks(self.MOUNTINFO.replace("/ / ro,relatime", "/ / rw,relatime")), ["root-rw"])

    def test_input_mount_without_ro_is_a_leak(self):
        leak = self.checks()["input_leaks"]
        self.assertEqual(leak(self.MOUNTINFO), [])  # 입력이 아닌 쓰기 가능한 /proc·/tmp는 대상이 아니다
        for point in ("/in/m2_grade.py", "/in/bundle.zip", "/in/case"):
            line = next(item for item in self.MOUNTINFO.splitlines() if f" {point} " in item)
            for options in ("rw", "rw,relatime", "rw,errors=remount-ro"):
                changed = self.MOUNTINFO.replace(line, line.replace(f"{point} ro -", f"{point} {options} -"))
                self.assertEqual(leak(changed), ["in-rw:" + point], (point, options))
        # 슈퍼블록 옵션(" - " 뒤)만 ro인 것은 읽기 전용 마운트가 아니다
        self.assertEqual(leak(self.MOUNTINFO.replace("/in/case ro - xfs /dev/x ro", "/in/case rw - xfs /dev/x ro")),
                         ["in-rw:/in/case"])
        # 같은 지점에 쓰기 가능한 마운트가 겹쳐 있으면 한 번만 낸다
        self.assertEqual(leak(self.MOUNTINFO + "11 1 8:1 /c /in/case rw - xfs /dev/x rw\n" * 2), ["in-rw:/in/case"])

    def test_writable_input_reaches_the_probe_verdict(self):
        changed = self.MOUNTINFO.replace("/in/bundle.zip ro -", "/in/bundle.zip rw -")
        self.assertEqual(self.probe_leaks(changed), ["in-rw:/in/bundle.zip"])

    def test_extra_bind_mounts_homes_and_missing_or_duplicate_inputs_are_leaks(self):
        leak = self.checks()["mount_leaks"]
        self.assertIn("mount:/home/u", leak(self.MOUNTINFO + "11 1 8:1 /h /home/u rw - xfs /dev/x rw\n"))
        self.assertIn("mount:/root", leak(self.MOUNTINFO + "11 1 8:1 /r /root rw - xfs /dev/x rw\n"))
        self.assertIn("in-mounts", leak(self.MOUNTINFO + "11 1 8:1 /z /in/extra ro - xfs /dev/x ro\n"))
        self.assertIn("in-mounts", leak(self.MOUNTINFO.replace("/in/case", "/in/other")))
        self.assertIn("in-mounts", leak("\n".join(self.MOUNTINFO.splitlines()[:-3]) + "\n"))
        self.assertIn("in-mounts", leak(self.MOUNTINFO + "11 1 8:1 /c /in/case ro - xfs /dev/x ro\n"))

    def test_etc_and_run_are_allowed_only_as_exact_paths_not_prefixes(self):
        checks = self.checks()
        self.assertEqual(checks["SYSTEM_PREFIXES"], ("/proc", "/sys", "/dev"))
        for base in ("/etc", "/run"):
            self.assertFalse(any(base == p or base.startswith(p + "/") or p.startswith(base + "/")
                                 for p in checks["SYSTEM_PREFIXES"]))
        exact = set(checks["SYSTEM_MOUNTS"])
        self.assertEqual({p for p in exact if p.startswith(("/etc", "/run"))},
                         {"/etc/hosts", "/etc/hostname", "/etc/resolv.conf", "/run/.containerenv"})
        leak = checks["mount_leaks"]
        for point in ("/etc", "/etc/ssh", "/etc/hosts/x", "/etc/hostnames", "/etc/resolv.conf.d", "/run", "/run/secrets",
                      "/run/user/1000", "/run/.containerenv/x", "/run/.containerenvx", "/tmpx", "/tmp/x", "/devx",
                      "/sysx", "/procx"):
            self.assertIn("mount:" + point, leak(self.MOUNTINFO + f"11 1 8:1 /z {point} rw - xfs /dev/x rw\n"), point)
        for point in ("/etc/hosts", "/etc/hostname", "/etc/resolv.conf", "/run/.containerenv", "/proc/sys",
                      "/sys/fs/cgroup", "/dev/shm"):
            extra = "" if point in self.MOUNTINFO else f"11 1 8:1 /z {point} rw - xfs /dev/x rw\n"
            self.assertEqual(leak(self.MOUNTINFO + extra), [], point)
        # 컨테이너 래퍼가 주는 /dev/shm tmpfs는 /dev 접두사로 허용된다
        self.assertEqual(leak(self.MOUNTINFO + "11 3 0:9 / /dev/shm rw,nosuid - tmpfs shm rw\n"), [])

    def test_mount_point_escapes_are_decoded(self):
        self.assertEqual(self.checks()["mount_points"]("1 0 0:1 / /a\\040b rw - x"), ["/a b"])

    def test_nonempty_home_directories_are_leaks_and_unlistable_ones_are_not(self):
        dir_leaks = self.checks()["dir_leaks"]
        with tempfile.TemporaryDirectory() as tmp:
            empty, full = Path(tmp) / "empty", Path(tmp) / "full"
            empty.mkdir()
            full.mkdir()
            (full / "x").write_text("x", encoding="utf-8")
            self.assertEqual(dir_leaks((str(empty), str(Path(tmp) / "missing"))), [])
            self.assertEqual(dir_leaks((str(empty), str(full))), ["not-empty:" + str(full)])

    def test_expected_dummy_results_are_written_the_same_way_everywhere(self):
        plan = (ROOT / "docs" / "M2-PLAN.md").read_text(encoding="utf-8")
        for text in (plan, md.__doc__):
            for needle in ("dummy-good", "F2P 2/2, P2P 3/3", "dummy-bad", "F2P 0/2, P2P 3/3"):
                self.assertIn(needle, text)
        self.assertEqual(self.grade("dummy-good.zip"), ("PASS", 2, 3))
        self.assertEqual(self.grade("dummy-bad.zip"), ("FAIL", 0, 3))

    def test_existing_output_folder_is_never_overwritten(self):
        with self.assertRaises(FileExistsError):
            md.make(self.out)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(md.main([str(self.out)]), 2)
            self.assertEqual(md.main([]), 2)
        self.assertIn("출력 오류", err.getvalue())

    def test_generator_parses_as_python_39_and_uses_only_standard_modules(self):
        source = (ROOT / "scripts" / "m2_make_dummy.py").read_text(encoding="utf-8")
        tree = ast.parse(source, feature_version=(3, 9))
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.update(item.name.split(".")[0] for item in node.names)
        self.assertLessEqual(found, {"json", "sys", "zipfile", "pathlib"})


if __name__ == "__main__":
    unittest.main()
