import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugins/myway/skills/rhel-cve/scripts/evr_compare.py"
SPEC = importlib.util.spec_from_file_location("rhel_evr_compare", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
TRUTH = ROOT / "tests/fixtures/rpm_vercmp_6.0.2.tsv"
EVR_TRUTH = ROOT / "tests/fixtures/rpm_evrcmp_6.0.2.tsv"


class AgainstRealRpm(unittest.TestCase):
    """정답은 실제 rpm 6.0.2의 rpm.vercmp 출력이다(문자열 쌍 2704개, 하이픈·IPv4 꼴 포함 쌍 제외)."""

    def test_every_pair_matches_rpm(self):
        rows = [line.split("\t") for line in TRUTH.read_text(encoding="utf-8").splitlines() if line]
        self.assertGreater(len(rows), 2600)
        wrong = [(a, b, int(r), MODULE.vercmp(a, b)) for a, b, r in rows if MODULE.vercmp(a, b) != int(r)]
        self.assertEqual(wrong[:10], [])

    def test_full_evr_pairs_match_rpm(self):
        """epoch·version·release 전체 문자열의 비교(compare)도 rpm 출력과 같다."""
        rows = [line.split("\t") for line in EVR_TRUTH.read_text(encoding="utf-8").splitlines() if line]
        self.assertGreater(len(rows), 1700)
        wrong = []
        for a, b, expected in rows:
            got = MODULE.compare(a, b)["result"] if "-" in a and "-" in b else None
            if got != int(expected):
                wrong.append((a, b, int(expected), got))
        self.assertEqual(wrong[:10], [])
        self.assertTrue(any(":" in a for a, _, _ in rows))

    def test_truth_covers_tilde_caret_and_zero_padding(self):
        text = TRUTH.read_text(encoding="utf-8")
        for needle in ("1.0~rc1", "1.0^git1", "001", "1.el9_4.10"):
            self.assertIn(needle, text)


class EvrBehaviour(unittest.TestCase):
    def test_epoch_dominates_version(self):
        self.assertEqual(MODULE.compare("1:1.0-1.el9", "0:9.9-9.el9")["result"], 1)

    def test_missing_epoch_is_zero(self):
        self.assertEqual(MODULE.compare("5.14.0-1.el9", "0:5.14.0-1.el9")["result"], 0)

    def test_release_decides_when_version_equal(self):
        out = MODULE.compare("5.14.0-427.13.1.el9_4", "5.14.0-427.13.10.el9_4")
        self.assertEqual((out["result"], out["decided_by"]), (-1, "release"))

    def test_string_sort_would_be_wrong(self):
        # 문자열 정렬이면 "1.el9_4.10" < "1.el9_4.2"로 잘못 나온다
        self.assertLess("1.el9_4.10", "1.el9_4.2")
        self.assertEqual(MODULE.compare("1.0-1.el9_4.10", "1.0-1.el9_4.2")["result"], 1)

    def test_tilde_prerelease_is_older(self):
        self.assertEqual(MODULE.compare("1.0~rc1-1", "1.0-1")["result"], -1)


class RejectsBadInput(unittest.TestCase):
    def test_missing_release(self):
        with self.assertRaises(ValueError):
            MODULE.parse_evr("5.14.0")

    def test_arch_suffix_rejected(self):
        with self.assertRaises(ValueError):
            MODULE.parse_evr("0:5.14.0-1.el9.x86_64")

    def test_package_name_prefix_rejected(self):
        for bad in ("openssl-3.0.7-27.el9", "kernel-0:5.14.0-427.13.1.el9_4", "openssl-1:3.0.7-27.el9"):
            with self.assertRaises(ValueError, msg=bad):
                MODULE.parse_evr(bad)

    def test_two_different_package_names_do_not_compare(self):
        with self.assertRaises(ValueError):
            MODULE.compare("openssl-3.0.7-27.el9", "curl-7.76.1-29.el9")

    def test_non_numeric_epoch_rejected(self):
        with self.assertRaises(ValueError):
            MODULE.parse_evr("a:1.0-1")

    def test_whitespace_and_empty_rejected(self):
        for bad in ("", "1.0 -1", "-1", "1.0-"):
            with self.assertRaises(ValueError):
                MODULE.parse_evr(bad)

    def test_cli_exit_codes(self):
        self.assertEqual(MODULE.main(["1.0-1", "1.0-2"]), 0)
        self.assertEqual(MODULE.main(["1.0", "1.0-2"]), 2)

class AsciiDigitsOnly(unittest.TestCase):
    def test_non_ascii_digit_epoch_is_rejected(self):
        for bad in ("\u0663:1.0-1", "\uff13:1.0-1"):
            with self.assertRaises(ValueError):
                MODULE.parse_evr(bad)

if __name__ == "__main__":
    unittest.main()
