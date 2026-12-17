import copy
import json
import tempfile
import subprocess
import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import compare_evaluations  # noqa: E402


def fixture():
    context = {"cases": "set-a", "rubric": "rubric-a", "scorer": "scorer-a", "environment": "env-a"}
    trials = [
        {"case": "case-a", "repeat": 1, "baseline": "FAIL", "candidate": "PASS"},
        {"case": "case-b", "repeat": 1, "baseline": "PASS", "candidate": "FAIL"},
        {"case": "case-c", "repeat": 1, "baseline": "PASS", "candidate": "PASS"},
        {"case": "case-d", "repeat": 1, "baseline": "FAIL", "candidate": "FAIL"},
        {"case": "case-e", "repeat": 1, "baseline": "TIMEOUT", "candidate": "NOT_RUN"},
    ]
    return {"schema_version": 1, "judgment_source": "human",
            "context": {"baseline": dict(context), "candidate": dict(context)},
            "planned": [{"case": trial["case"], "repeat": trial["repeat"]} for trial in trials],
            "trials": trials}


class ComparisonTests(unittest.TestCase):
    def test_counts_preserve_every_planned_pair_and_incomplete_sides(self):
        report = compare_evaluations.summarize(fixture())
        self.assertEqual(report["pairs"], {"planned": 5, "judged": 4, "incomplete": 1,
                           "fail_to_pass": 1, "pass_to_fail": 1, "pass_to_pass": 1, "fail_to_fail": 1})
        self.assertEqual(report["status_counts"]["baseline"]["TIMEOUT"], 1)
        self.assertEqual(report["status_counts"]["candidate"]["NOT_RUN"], 1)
        self.assertEqual(report["context_status"], "UNVERIFIED")
        self.assertEqual(report["missing_context"], list(compare_evaluations.ADDITIONAL_CONTEXT_KEYS))
        self.assertNotIn("case-a", json.dumps(report))

    def test_unknown_and_changed_context_never_imply_comparability(self):
        doc = fixture()
        doc["context"]["candidate"]["environment"] = None
        doc["context"]["candidate"]["scorer"] = "scorer-b"
        report = compare_evaluations.summarize(doc)
        self.assertEqual(report["context_status"], "UNVERIFIED")
        self.assertEqual(report["missing_context"], ["environment", *compare_evaluations.ADDITIONAL_CONTEXT_KEYS])
        self.assertEqual(report["different_context"], ["scorer"])
        self.assertEqual(report["pairs"]["planned"], 5)

    def test_expanded_context_requires_matching_model_budget_tools_and_prompt(self):
        doc = fixture()
        doc["schema_version"] = 2
        for side in ("baseline", "candidate"):
            doc["context"][side].update({key: f"{key}-a" for key in compare_evaluations.ADDITIONAL_CONTEXT_KEYS})
        report = compare_evaluations.summarize(doc)
        self.assertEqual(report["context_status"], "DECLARED_MATCH")
        self.assertEqual(report["schema_version"], 2)
        for key in compare_evaluations.ADDITIONAL_CONTEXT_KEYS:
            with self.subTest(key=key):
                changed = copy.deepcopy(doc)
                changed["context"]["candidate"][key] = "different"
                self.assertEqual(compare_evaluations.summarize(changed)["different_context"], [key])
                changed["context"]["candidate"][key] = None
                self.assertEqual(compare_evaluations.summarize(changed)["missing_context"], [key])
                del changed["context"]["candidate"][key]
                with self.assertRaises(ValueError):
                    compare_evaluations.summarize(changed)

    def test_duplicate_missing_and_invalid_records_are_rejected(self):
        variants = []
        x = fixture(); x["trials"].append(copy.deepcopy(x["trials"][0])); variants.append(x)
        x = fixture(); x["trials"][0]["repeat"] = True; variants.append(x)
        x = fixture(); x["trials"][0]["candidate"] = "SUCCESS"; variants.append(x)
        x = fixture(); del x["context"]["baseline"]["rubric"]; variants.append(x)
        x = fixture(); x["judgment_source"] = "mixed"; variants.append(x)
        x = fixture(); x["trials"] = []; variants.append(x)
        x = fixture(); x["trials"].pop(); variants.append(x)
        x = fixture(); x["planned"].append(dict(x["planned"][0])); variants.append(x)
        x = fixture(); x["trials"][0]["case"] = "unplanned"; variants.append(x)
        x = fixture(); x["context"]["baseline"]["rubric"] = "UNKNOWN"; variants.append(x)
        x = fixture(); x["trials"][0]["extra"] = "unexpected"; variants.append(x)
        for item in variants:
            with self.subTest(item=item):
                self.assertRaises(ValueError, compare_evaluations.summarize, item)

    def test_cli_rejects_duplicate_json_members_and_accepts_valid_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "record.json"
            path.write_text(json.dumps(fixture()), encoding="utf-8")
            good = subprocess.run([sys.executable, str(ROOT / "scripts/compare_evaluations.py"), str(path)],
                                  capture_output=True, text=True, timeout=20)
            self.assertEqual(good.returncode, 0, good.stderr)
            report = json.loads(good.stdout)
            self.assertEqual(report["pairs"]["planned"], 5)
            path.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
            bad = subprocess.run([sys.executable, str(ROOT / "scripts/compare_evaluations.py"), str(path)],
                                 capture_output=True, text=True, timeout=20)
            self.assertNotEqual(bad.returncode, 0)
            self.assertNotIn(str(path), bad.stderr)
            path.write_text('{"schema_version":1,"schema_\\u0076ersion":1}', encoding="utf-8")
            escaped_duplicate = subprocess.run([sys.executable, str(ROOT / "scripts/compare_evaluations.py"), str(path)],
                                               capture_output=True, text=True, timeout=20)
            self.assertNotEqual(escaped_duplicate.returncode, 0)
            path.write_bytes(b" " * (compare_evaluations.MAX_BYTES + 1))
            oversized = subprocess.run([sys.executable, str(ROOT / "scripts/compare_evaluations.py"), str(path)],
                                       capture_output=True, text=True, timeout=20)
            self.assertNotEqual(oversized.returncode, 0)


def record(cases):
    """cases: {사례 이름: [(기준 판정, 후보 판정), ...]} (반복 번호는 1부터)."""
    context = {"cases": "set-a", "rubric": "rubric-a", "scorer": "scorer-a", "environment": "env-a"}
    trials = [{"case": name, "repeat": index, "baseline": pair[0], "candidate": pair[1]}
              for name, pairs in cases.items() for index, pair in enumerate(pairs, 1)]
    return {"schema_version": 1, "judgment_source": "human",
            "context": {"baseline": dict(context), "candidate": dict(context)},
            "planned": [{"case": t["case"], "repeat": t["repeat"]} for t in trials], "trials": trials}


IMPROVE = ("FAIL", "PASS")
WORSEN = ("PASS", "FAIL")
SAME = ("PASS", "PASS")


class CaseUnitTests(unittest.TestCase):
    """반복 실행은 독립 표본이 아니므로 판정 단위는 사례다(D-084)."""

    def verdict(self, cases, margin=0.05):
        return compare_evaluations.summarize(record(cases), margin)["statistics"]

    def test_one_case_repeated_cannot_be_improved(self):
        out = self.verdict({"only": [IMPROVE] * 10})
        self.assertEqual(out["statistical_verdict"], "INCONCLUSIVE_UNDERPOWERED")
        self.assertEqual(out["cases"]["judged"], 1)
        self.assertEqual(out["cases"]["better"], 1)

    def test_distinct_cases_all_improved_is_improved(self):
        out = self.verdict({f"c{i}": [IMPROVE] for i in range(10)})
        self.assertEqual(out["statistical_verdict"], "IMPROVED")
        self.assertEqual(out["sign_test_p_two_sided"], 0.001953)

    def test_five_cases_cannot_reach_significance(self):
        out = self.verdict({f"c{i}": [IMPROVE] for i in range(5)})
        self.assertEqual(out["statistical_verdict"], "INCONCLUSIVE_UNDERPOWERED")
        self.assertEqual(out["min_cases_for_significance"], 6)

    def test_six_cases_can_reach_significance(self):
        out = self.verdict({f"c{i}": [IMPROVE] for i in range(6)})
        self.assertEqual(out["statistical_verdict"], "IMPROVED")

    def test_case_vote_is_the_majority_of_its_repeats_and_ties_are_dropped(self):
        cases = {"a": [IMPROVE, IMPROVE, WORSEN], "b": [WORSEN, IMPROVE], "c": [SAME, SAME],
                 "d": [WORSEN, WORSEN, IMPROVE]}
        out = self.verdict(cases)["cases"]
        self.assertEqual((out["judged"], out["better"], out["worse"], out["tied"]), (4, 1, 1, 2))

    def test_unjudged_repeats_do_not_make_a_case_count(self):
        cases = {"a": [("UNJUDGED", "PASS")], "b": [("NOT_RUN", "NOT_RUN")]}
        out = self.verdict(cases)
        self.assertEqual(out["statistical_verdict"], "NO_JUDGED_PAIRS")
        self.assertEqual(out["cases"]["judged"], 0)

    def test_pair_level_counts_are_still_reported(self):
        report = compare_evaluations.summarize(record({"only": [IMPROVE] * 10}), 0.05)
        self.assertEqual(report["pairs"]["fail_to_pass"], 10)
        self.assertEqual(report["statistics"]["unit"], "case")


def votes(better, worse, tied):
    return {"judged": better + worse + tied, "better": better, "worse": worse, "tied": tied}


class StatisticsTests(unittest.TestCase):
    """정확 부호검정, Wilson 구간, 노이즈 기준 판정."""

    def test_sign_test_known_values(self):
        self.assertEqual(compare_evaluations.sign_test_p(0, 0), None)
        self.assertEqual(compare_evaluations.sign_test_p(5, 0), 0.0625)   # 2 * (1/32)
        self.assertEqual(compare_evaluations.sign_test_p(1, 1), 1.0)
        self.assertEqual(compare_evaluations.sign_test_p(10, 0), 0.001953)  # 2 * (1/1024)
        self.assertEqual(compare_evaluations.sign_test_p(3, 7), compare_evaluations.sign_test_p(7, 3))

    def test_wilson_known_values(self):
        low, high = compare_evaluations.wilson(8, 10)
        self.assertAlmostEqual(low, 0.4902, places=3)
        self.assertAlmostEqual(high, 0.9433, places=3)
        self.assertEqual(compare_evaluations.wilson(0, 0), None)
        self.assertEqual(compare_evaluations.wilson(10, 10)[1], 1.0)

    def test_small_samples_are_inconclusive_even_when_all_pairs_improve(self):
        counts = {"judged": 4, "fail_to_pass": 4, "pass_to_fail": 0, "pass_to_pass": 0, "fail_to_fail": 0}
        out = compare_evaluations.statistics(counts, 0.05, votes(4, 0, 0))
        self.assertEqual(out["statistical_verdict"], "INCONCLUSIVE_UNDERPOWERED")  # 사례 4건은 어떻게 나와도 유의할 수 없다

    def test_significant_difference_needs_noise_baseline(self):
        counts = {"judged": 20, "fail_to_pass": 12, "pass_to_fail": 0, "pass_to_pass": 5, "fail_to_fail": 3}
        self.assertEqual(compare_evaluations.statistics(counts, None, votes(12, 0, 8))["statistical_verdict"], "INCONCLUSIVE_NO_NOISE_BASELINE")
        self.assertEqual(compare_evaluations.statistics(counts, 0.1, votes(12, 0, 8))["statistical_verdict"], "IMPROVED")
        self.assertEqual(compare_evaluations.statistics(counts, 0.7, votes(12, 0, 8))["statistical_verdict"], "INCONCLUSIVE")

    def test_worsened_and_no_pairs(self):
        counts = {"judged": 20, "fail_to_pass": 0, "pass_to_fail": 12, "pass_to_pass": 5, "fail_to_fail": 3}
        self.assertEqual(compare_evaluations.statistics(counts, 0.1, votes(0, 12, 8))["statistical_verdict"], "WORSENED")
        empty = {"judged": 0, "fail_to_pass": 0, "pass_to_fail": 0, "pass_to_pass": 0, "fail_to_fail": 0}
        self.assertEqual(compare_evaluations.statistics(empty, 0.1, votes(0, 0, 0))["statistical_verdict"], "NO_JUDGED_PAIRS")

    def test_summarize_includes_statistics_and_cli_noise_margin(self):
        report = compare_evaluations.summarize(fixture())
        self.assertIn("statistics", report)
        self.assertEqual(report["statistics"]["statistical_verdict"], "INCONCLUSIVE_UNDERPOWERED")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "r.json"
            path.write_text(json.dumps(fixture()), encoding="utf-8")
            ok = subprocess.run([sys.executable, str(ROOT / "scripts/compare_evaluations.py"), str(path), "--noise-margin", "0.1"], capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0)
            bad = subprocess.run([sys.executable, str(ROOT / "scripts/compare_evaluations.py"), str(path), "--noise-margin", "2"], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 2)
