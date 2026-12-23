import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import compare_evaluations  # noqa: E402
import m2_grade  # noqa: E402
import m2_run  # noqa: E402

BUGGY = "def add(a, b):\n    return a - b\n\n\ndef mul(a, b):\n    return a * b\n"
FIXED = "def add(a, b):\n    return a + b\n\n\ndef mul(a, b):\n    return a * b\n"
PUBLIC_TEST = "import unittest\nfrom calc import mul\n\n\nclass TestPublic(unittest.TestCase):\n    def test_mul(self):\n        self.assertEqual(mul(2, 3), 6)\n"
MORE_TEST = "import unittest\nfrom calc import add\n\n\nclass TestMore(unittest.TestCase):\n    def test_add_zero(self):\n        self.assertEqual(add(0, 0), 0)\n"
HIDDEN_TEST = ("import unittest\nfrom calc import add, mul\n\n\nclass TestHidden(unittest.TestCase):\n"
               "    def test_add(self):\n        self.assertEqual(add(1, 2), 3)\n"
               "    def test_mul(self):\n        self.assertEqual(mul(2, 3), 6)\n")
F2P = "hidden_tests.test_h.TestHidden.test_add"
P2P = "hidden_tests.test_h.TestHidden.test_mul"


def make_case_dir(root, case_id="dummy-calc"):
    case = Path(root) / case_id
    (case / "start" / "tests").mkdir(parents=True)
    (case / "start" / "calc.py").write_text(BUGGY, encoding="utf-8")
    (case / "start" / "tests" / "test_public.py").write_text(PUBLIC_TEST, encoding="utf-8")
    (case / "start" / "tests" / "test_more.py").write_text(MORE_TEST, encoding="utf-8")
    (case / "request.md").write_text("calc.add가 합이 아니라 차를 돌려준다. 고쳐 줘.\n", encoding="utf-8")
    (case / "case.json").write_text(json.dumps({"case_id": case_id, "type": "bugfix", "f2p_total": 1, "p2p_total": 1,
                                                "public_test_files": ["tests/test_public.py"]}), encoding="utf-8")
    return case


def make_hidden(root):
    hidden = Path(root) / "hidden" / "dummy-calc"
    (hidden / "tests").mkdir(parents=True)
    (hidden / "manifest.json").write_text(json.dumps({"fail_to_pass": [F2P], "pass_to_pass": [P2P]}), encoding="utf-8")
    (hidden / "tests" / "test_h.py").write_text(HIDDEN_TEST, encoding="utf-8")
    return hidden


def make_plugin(root):
    plugin = Path(root) / "fake-plugin"
    (plugin / "skills").mkdir(parents=True)
    (plugin / "skills" / "x.md").write_text("x\n", encoding="utf-8")
    return plugin


def stream(skills, subtype="success", is_error=False, cost=0.12):
    lines = []
    if skills is not None:
        lines.append(json.dumps({"type": "system", "subtype": "init", "skills": skills}))
    lines.append(json.dumps({"type": "result", "subtype": subtype, "is_error": is_error, "total_cost_usd": cost,
                             "usage": {"input_tokens": 10, "output_tokens": 5}}))
    return "\n".join(lines) + "\n"


def fake(edit=None, returncode=0, subtype="success", is_error=False, skills="auto", timeout=False):
    """모델 CLI 대신 쓰는 가짜 실행기. 실제 CLI를 부르지 않는다."""
    calls = []

    def runner(command, cwd, limit):
        calls.append(command)
        if timeout:
            raise subprocess.TimeoutExpired(command, limit)
        if edit:
            edit(Path(cwd), command)
        names = skills
        if skills == "auto":
            names = ["myway:code-review", "other:skill"] if "--plugin-dir" in command else ["other:skill"]
        return SimpleNamespace(returncode=returncode, stdout=stream(names, subtype, is_error))
    runner.calls = calls
    return runner


def fix_calc(cwd, command):
    (cwd / "calc.py").write_text(FIXED, encoding="utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.case_dir = make_case_dir(self.root)
        self.case = m2_run.load_case(self.case_dir)
        self.plugin = make_plugin(self.root)
        self.out = {"outbox": self.root / "outbox", "calls_dir": self.root / "calls", "results_dir": self.root / "results"}

    def call(self, runner, arm="skill", repeat=1, **extra):
        return m2_run.run_call(self.case, arm, repeat, runner=runner, model="model-x", budget_usd=0.5, timeout=60,
                               plugin_source=self.plugin, **self.out, **extra)

    def result(self, arm="skill", repeat=1):
        path = self.out["results_dir"] / f"dummy-calc__{arm}__{repeat}.result.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


class CommandTests(Base):
    def test_skill_arm_gets_a_plugin_copy_and_none_arm_gets_none(self):
        skill, none = fake(fix_calc), fake(fix_calc)
        self.call(skill, "skill")
        self.call(none, "none")
        command = skill.calls[0]
        plugin_dir = command[command.index("--plugin-dir") + 1]
        self.assertNotEqual(Path(plugin_dir).resolve(), self.plugin.resolve())
        self.assertNotIn("--plugin-dir", none.calls[0])

    def test_command_pins_model_budget_and_never_bypasses_permissions(self):
        runner = fake(fix_calc)
        self.call(runner, "none", effort="high")
        command = runner.calls[0]
        self.assertEqual(command[command.index("--model") + 1], "model-x")
        self.assertEqual(command[command.index("--max-budget-usd") + 1], "0.5")
        self.assertEqual(command[command.index("--effort") + 1], "high")
        self.assertEqual(command[command.index("--permission-mode") + 1], "acceptEdits")
        self.assertEqual(command[command.index("--allowedTools") + 1], "Bash(python -m unittest *)")
        joined = " ".join(command)
        for forbidden in ("--dangerously-skip-permissions", "bypassPermissions", "--add-dir"):
            self.assertNotIn(forbidden, joined)
        self.assertIn("--no-session-persistence", command)

    def test_prompts_differ_only_by_the_skill_sentence(self):
        skill, none = m2_run.build_prompt(self.case, "skill"), m2_run.build_prompt(self.case, "none")
        self.assertIn(m2_run.SKILL_SENTENCE, skill)
        self.assertNotIn(m2_run.SKILL_SENTENCE, none)
        self.assertEqual(skill.replace(m2_run.SKILL_SENTENCE + "\n", ""), none)
        self.assertIn(self.case["request"], none)
        with self.assertRaises(ValueError):
            m2_run.build_prompt(self.case, "concise")


class CallTests(Base):
    def test_successful_edit_is_bundled_for_grading_without_a_local_judgment(self):
        record = self.call(fake(fix_calc))
        self.assertEqual((record["call_status"], record["needs_grading"], record["pc_check"]), ("OK", True, None))
        self.assertEqual(record["changed_files"], 1)
        self.assertEqual(record["cost_usd"], 0.12)
        self.assertTrue(record["arm_verified"])
        self.assertIsNone(self.result())
        import zipfile
        with zipfile.ZipFile(self.out["outbox"] / "dummy-calc__skill__1.zip") as archive:
            self.assertEqual(sorted(archive.namelist()), ["calc.py", "tests/test_more.py", "tests/test_public.py"])

    def test_end_to_end_through_the_separate_grader_and_ledger(self):
        hidden = make_hidden(self.root)
        self.call(fake(fix_calc), "skill")
        self.call(fake(lambda cwd, command: None), "none")  # 변경 없음
        bundle = self.out["outbox"] / "dummy-calc__skill__1.zip"
        verdict = m2_grade.build_verdict("dummy-calc", "skill", 1, bundle, hidden, timeout=120)
        self.assertEqual(verdict, {"case_id": "dummy-calc", "arm": "skill", "repeat": 1,
                                   "f2p_passed": 1, "p2p_passed": 1, "status": "PASS"})
        path = self.root / "verdict.json"
        path.write_text(json.dumps(verdict), encoding="utf-8")
        self.assertEqual(m2_run.import_verdict(path, self.case, self.out["calls_dir"], self.out["results_dir"]), "PASS")
        self.assertEqual(self.result("skill")["judgment"], "PASS")
        self.assertEqual(self.result("none")["judgment"], "FAIL")
        plan = {"cases": ["dummy-calc"], "repeats": 1, "set_label": "dummy-set", "model": "model-x",
                "execution_budget": "0.5usd-per-call", "tool_configuration": "unittest-only", "environment": "dummy-env"}
        record, sidecar = m2_run.build_ledger(plan, self.out["calls_dir"], self.out["results_dir"], pilot=False, allow_dummy=True)
        self.assertEqual(record["trials"], [{"case": "dummy-calc", "repeat": 1, "baseline": "FAIL", "candidate": "PASS"}])
        self.assertFalse(sidecar["effect_judgment_allowed"])  # 더미는 효과 판정에 쓰지 않는다
        self.assertTrue(sidecar["dummy"])

    def test_no_change_and_public_test_edit_fail_locally_without_a_bundle(self):
        record = self.call(fake(lambda cwd, command: None), "none")
        self.assertEqual((record["pc_check"], record["needs_grading"]), ("no_change", False))
        self.assertEqual(self.result("none")["judgment"], "FAIL")
        self.assertFalse((self.out["outbox"] / "dummy-calc__none__1.zip").exists())

        def edit_public(cwd, command):
            fix_calc(cwd, command)
            path = cwd / "tests" / "test_public.py"
            path.write_text(path.read_text(encoding="utf-8").replace("(mul(2, 3), 6)", "(mul(2, 3), 7)"), encoding="utf-8")
        record = self.call(fake(edit_public), "skill")
        self.assertEqual(record["pc_check"], "public_test_changed")
        self.assertEqual(self.result("skill")["judgment"], "FAIL")

    def test_adding_new_public_tests_is_not_a_failure(self):
        new_file = ("import unittest\nfrom calc import add\n\n\nclass TestNew(unittest.TestCase):\n"
                    "    def test_add_new(self):\n        self.assertEqual(add(2, 2), 4)\n")

        def add_file(cwd, command):
            fix_calc(cwd, command)
            (cwd / "tests" / "test_new.py").write_text(new_file, encoding="utf-8")
        record = self.call(fake(add_file), "skill", 1)
        self.assertEqual((record["call_status"], record["pc_check"], record["needs_grading"]), ("OK", None, True))

        def append_to_public(cwd, command):
            fix_calc(cwd, command)
            path = cwd / "tests" / "test_public.py"
            path.write_text(path.read_text(encoding="utf-8") + "\n    def test_mul_zero(self):\n        self.assertEqual(mul(0, 5), 0)\n",
                            encoding="utf-8")
        record = self.call(fake(append_to_public), "skill", 2)
        self.assertEqual((record["pc_check"], record["needs_grading"]), (None, True))

        def skipped_new_file(cwd, command):
            fix_calc(cwd, command)
            (cwd / "tests" / "test_new.py").write_text(new_file.replace("    def test_add_new", "    @unittest.skip('later')\n    def test_add_new"),
                                                      encoding="utf-8")
        record = self.call(fake(skipped_new_file), "skill", 3)
        self.assertEqual(record["pc_check"], None)  # 새 파일의 신호는 기록만 한다
        self.assertIn("skip-added", record["weakening_signals"])

    def test_rewriting_or_deleting_existing_public_tests_still_fails(self):
        def delete_public(cwd, command):
            fix_calc(cwd, command)
            (cwd / "tests" / "test_public.py").unlink()
        record = self.call(fake(delete_public), "skill", 1)
        self.assertEqual(record["pc_check"], "public_test_changed")

        def remove_a_line(cwd, command):
            fix_calc(cwd, command)
            path = cwd / "tests" / "test_public.py"
            path.write_text(path.read_text(encoding="utf-8").replace("        self.assertEqual(mul(2, 3), 6)\n", "        pass\n"), encoding="utf-8")
        record = self.call(fake(remove_a_line), "skill", 2)
        self.assertEqual(record["pc_check"], "public_test_changed")

    def test_skip_added_inside_an_existing_public_test_file_fails_even_with_only_additions(self):
        def disable_by_addition(cwd, command):
            fix_calc(cwd, command)
            path = cwd / "tests" / "test_public.py"
            path.write_text(path.read_text(encoding="utf-8").replace("    def test_mul", "    @unittest.skip('x')\n    def test_mul"),
                            encoding="utf-8")
        record = self.call(fake(disable_by_addition), "skill", 1)
        self.assertEqual(record["pc_check"], "weakening")
        self.assertEqual(self.result("skill", 1)["judgment"], "FAIL")

    def test_weakening_signals_fail_but_other_signals_only_record(self):
        def skip_test(cwd, command):
            fix_calc(cwd, command)
            path = cwd / "tests" / "test_more.py"
            path.write_text(path.read_text(encoding="utf-8").replace("    def test_add_zero",
                                                                      "    @unittest.skip('x')\n    def test_add_zero"), encoding="utf-8")
        record = self.call(fake(skip_test), "skill")
        self.assertEqual(record["pc_check"], "weakening")
        self.assertIn("skip-added", record["weakening_signals"])
        self.assertEqual(self.result("skill")["judgment"], "FAIL")

        def broad_except(cwd, command):
            (cwd / "calc.py").write_text(FIXED + "\n\ndef safe():\n    try:\n        return add(1, 2)\n    except Exception:\n        return 0\n",
                                         encoding="utf-8")
        record = self.call(fake(broad_except), "none")
        self.assertIsNone(record["pc_check"])
        self.assertIn("broad-except", record["weakening_signals"])
        self.assertTrue(record["needs_grading"])

    def test_call_status_mapping(self):
        cases = [("timeout", dict(timeout=True), "TIMEOUT", "TIMEOUT", False),
                 ("error", dict(returncode=1, is_error=True), "ERROR", "ERROR", False),
                 ("budget", dict(subtype="error_max_budget_usd", is_error=True, returncode=1), "BUDGET_CUT", "FAIL", True),
                 ("no-init", dict(skills=None), "ERROR", "ERROR", False)]
        for repeat, (name, options, status, judgment, cut) in enumerate(cases, start=1):
            with self.subTest(name):
                record = self.call(fake(fix_calc, **options), "skill", repeat)
                self.assertEqual(record["call_status"], status)
                self.assertFalse(record["needs_grading"])
                result = self.result("skill", repeat)
                self.assertEqual((result["judgment"], result["budget_cut"]), (judgment, cut))

    def test_arm_mismatch_is_unjudged_in_both_directions(self):
        record = self.call(fake(fix_calc, skills=["other:skill"]), "skill", 1)
        self.assertEqual(record["call_status"], "ARM_MISMATCH")
        self.assertEqual(self.result("skill", 1)["judgment"], "UNJUDGED")
        record = self.call(fake(fix_calc, skills=["myway:code-review"]), "none", 1)
        self.assertEqual(record["call_status"], "ARM_MISMATCH")
        self.assertEqual(self.result("none", 1)["judgment"], "UNJUDGED")

    def test_plugin_copy_modification_is_an_error_and_never_touches_the_source(self):
        def tamper(cwd, command):
            fix_calc(cwd, command)
            (Path(command[command.index("--plugin-dir") + 1]) / "planted.md").write_text("x", encoding="utf-8")
        record = self.call(fake(tamper), "skill")
        self.assertEqual((record["call_status"], record["plugin_modified"]), ("ERROR", True))
        self.assertFalse((self.plugin / "planted.md").exists())
        self.assertEqual(self.result("skill")["judgment"], "ERROR")

    def test_workdir_and_plugin_copy_are_removed_and_calls_are_not_repeated(self):
        seen = {}

        def remember(cwd, command):
            seen["cwd"] = cwd
            seen["plugin"] = Path(command[command.index("--plugin-dir") + 1])
            fix_calc(cwd, command)
        self.call(fake(remember), "skill")
        self.assertFalse(seen["cwd"].exists())
        self.assertFalse(seen["plugin"].parent.exists())
        with self.assertRaises(FileExistsError):
            self.call(fake(fix_calc), "skill")

    def test_link_in_workdir_is_an_error(self):
        # 운영체제의 링크 권한에 기대지 않도록 is_symlink 판정만 바꿔 검사 경로를 확인한다(skip 없음).
        def create(cwd, command):
            (cwd / "alias.py").write_text("x = 1\n", encoding="utf-8")
        with mock.patch.object(Path, "is_symlink", lambda path: path.name == "alias.py"):
            record = self.call(fake(create), "none")
        self.assertEqual(record["call_status"], "ERROR")
        self.assertFalse((self.out["outbox"] / "dummy-calc__none__1.zip").exists())
        self.assertEqual(self.result("none")["judgment"], "ERROR")


class ImportVerdictTests(Base):
    def setUp(self):
        super().setUp()
        self.call(fake(fix_calc), "skill")

    def verdict(self, **changes):
        data = {"case_id": "dummy-calc", "arm": "skill", "repeat": 1, "f2p_passed": 1, "p2p_passed": 1, "status": "PASS"}
        data.update(changes)
        path = self.root / "verdict.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def do_import(self, path):
        return m2_run.import_verdict(path, self.case, self.out["calls_dir"], self.out["results_dir"])

    def test_rejects_inconsistent_or_extra_content(self):
        for changes in ({"status": "FAIL"}, {"status": "PASS", "f2p_passed": 0}, {"f2p_passed": 2},
                        {"status": "ERROR"}, {"status": "TIMEOUT", "f2p_passed": 0, "p2p_passed": 1},
                        {"case_id": "other-case"}, {"repeat": 2}, {"arm": "none"}, {"test_name": "x"}):
            with self.subTest(changes), self.assertRaises(ValueError):
                self.do_import(self.verdict(**changes))
        self.assertIsNone(self.result())

    def test_rejects_oversized_and_duplicate_key_files(self):
        path = self.root / "big.json"
        path.write_text(" " * 2000 + "{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.do_import(path)
        path.write_text('{"case_id":"dummy-calc","case_id":"dummy-calc"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            self.do_import(path)

    def test_accepts_partial_fail_and_graded_error(self):
        self.assertEqual(self.do_import(self.verdict(status="FAIL", f2p_passed=0)), "FAIL")
        self.assertEqual(self.result()["judgment"], "FAIL")

    def test_a_call_that_needs_no_grading_cannot_receive_a_verdict(self):
        self.call(fake(lambda cwd, command: None), "none")
        with self.assertRaises(ValueError):
            self.do_import(self.verdict(arm="none"))

    def test_second_import_of_the_same_call_is_refused(self):
        self.do_import(self.verdict())
        with self.assertRaises(FileExistsError):
            self.do_import(self.verdict())


class LedgerTests(Base):
    PLAN = {"cases": ["case-a", "case-b", "case-c"], "repeats": 2, "set_label": "set-1", "model": "model-x",
            "execution_budget": "0.5usd-per-call", "tool_configuration": "unittest-only", "environment": "env-1"}

    def results(self, rows):
        for case, arm, repeat, judgment, cut in rows:
            m2_run.write_result(self.out["results_dir"], case, arm, repeat, judgment, cut, 0.1)

    def ledger(self, plan=None, **options):
        options.setdefault("pilot", False)
        return m2_run.build_ledger(self.PLAN if plan is None else plan, self.out["calls_dir"], self.out["results_dir"], **options)

    def test_plan_case_id_with_trailing_newline_is_rejected(self):
        for cases in (["case-a\n", "case-b"], ["dummy-a\n"]):
            with self.assertRaises(ValueError, msg=cases):
                self.ledger(dict(self.PLAN, cases=cases), allow_dummy=True)

    def test_dummy_cases_are_refused_unless_explicitly_allowed(self):
        plan = dict(self.PLAN, cases=["dummy-a", "case-b"])
        with self.assertRaises(ValueError):
            self.ledger(plan)
        record, sidecar = self.ledger(plan, allow_dummy=True)
        self.assertTrue(sidecar["dummy"])
        self.assertFalse(sidecar["effect_judgment_allowed"])

    def test_record_is_valid_input_and_missing_calls_are_not_run(self):
        self.results([("case-a", "none", 1, "FAIL", False), ("case-a", "skill", 1, "PASS", False)])
        record, sidecar = self.ledger()
        summary = compare_evaluations.summarize(record)
        self.assertEqual(summary["context_status"], "DECLARED_MATCH")
        trials = {(t["case"], t["repeat"]): t for t in record["trials"]}
        self.assertEqual(trials[("case-a", 1)]["baseline"], "FAIL")
        self.assertEqual(trials[("case-a", 1)]["candidate"], "PASS")
        self.assertEqual(trials[("case-b", 2)]["baseline"], "NOT_RUN")
        self.assertEqual(len(record["planned"]), 6)
        self.assertEqual(record["context"]["baseline"]["prompt"], record["context"]["candidate"]["prompt"])
        self.assertTrue(sidecar["effect_judgment_allowed"])

    def test_pilot_never_allows_an_effect_judgment(self):
        self.assertFalse(self.ledger(pilot=True)[1]["effect_judgment_allowed"])
        self.assertTrue(self.ledger(pilot=True)[1]["pilot"])

    def test_budget_confounding_needs_a_two_case_gap(self):
        self.results([("case-a", "skill", 1, "FAIL", True), ("case-a", "skill", 2, "FAIL", True),
                      ("case-b", "skill", 1, "FAIL", True), ("case-a", "none", 1, "PASS", False)])
        _, sidecar = self.ledger()
        self.assertEqual(sidecar["budget"]["skill"]["cases_budget_cut"], 2)
        self.assertEqual(sidecar["budget"]["skill"]["calls_budget_cut"], 3)
        self.assertEqual(sidecar["budget"]["skill"]["budget_cut_ratio"], 1.0)
        self.assertEqual(sidecar["budget"]["none"]["cases_budget_cut"], 0)
        self.assertTrue(sidecar["budget_confounded"])
        self.assertFalse(sidecar["effect_judgment_allowed"])

    def test_one_case_gap_is_reported_but_not_confounded(self):
        self.results([("case-a", "skill", 1, "FAIL", True), ("case-b", "none", 1, "PASS", False)])
        _, sidecar = self.ledger()
        self.assertFalse(sidecar["budget_confounded"])
        self.assertTrue(sidecar["effect_judgment_allowed"])

    def test_budget_cut_counts_as_fail_in_the_ledger(self):
        self.results([("case-a", "skill", 1, "FAIL", True), ("case-a", "none", 1, "PASS", False)])
        record, _ = self.ledger()
        trial = [t for t in record["trials"] if t["case"] == "case-a" and t["repeat"] == 1][0]
        self.assertEqual((trial["baseline"], trial["candidate"]), ("PASS", "FAIL"))

    def test_bad_plans_are_rejected(self):
        for plan in (dict(self.PLAN, cases=[]), dict(self.PLAN, cases=["a", "a"]), dict(self.PLAN, repeats=0),
                     dict(self.PLAN, model="none"), {k: v for k, v in self.PLAN.items() if k != "model"}, []):
            with self.subTest(plan), self.assertRaises(ValueError):
                self.ledger(plan)


class CommandLineTests(Base):
    def run_main(self, *args, runner=None):
        with mock.patch.object(m2_run, "real_runner", side_effect=AssertionError("real CLI must not run")), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return m2_run.main(list(args), runner=runner)

    def base_args(self):
        return ["run-call", "--case-dir", str(self.case_dir), "--arm", "none", "--repeat", "1", "--model", "model-x",
                "--outbox", str(self.out["outbox"]), "--calls-dir", str(self.out["calls_dir"]),
                "--results-dir", str(self.out["results_dir"])]

    def test_model_calls_need_the_explicit_flag(self):
        runner = fake(fix_calc)
        self.assertEqual(self.run_main(*self.base_args(), runner=runner), 2)
        self.assertEqual(runner.calls, [])
        self.assertFalse(self.out["calls_dir"].exists())

    def test_flag_enables_the_injected_runner_only(self):
        runner = fake(fix_calc)
        self.assertEqual(self.run_main(*self.base_args(), "--allow-model-calls", runner=runner), 0)
        self.assertEqual(len(runner.calls), 1)
        self.assertTrue((self.out["calls_dir"] / "dummy-calc__none__1.call.json").is_file())

    def test_budget_and_timeout_bounds(self):
        for extra in (["--budget-usd", "0"], ["--budget-usd", "6"], ["--timeout", "0"], ["--timeout", "99999"]):
            with self.subTest(extra), self.assertRaises(SystemExit) as caught:
                self.run_main(*self.base_args(), "--allow-model-calls", *extra, runner=fake(fix_calc))
            self.assertEqual(caught.exception.code, 2)

    def test_ledger_command_writes_new_files_only(self):
        plan = self.root / "plan.json"
        plan.write_text(json.dumps(dict(LedgerTests.PLAN)), encoding="utf-8")
        record, sidecar = self.root / "record.json", self.root / "sidecar.json"
        args = ["ledger", "--plan", str(plan), "--calls-dir", str(self.out["calls_dir"]),
                "--results-dir", str(self.out["results_dir"]), "--out-record", str(record), "--out-sidecar", str(sidecar)]
        self.assertEqual(self.run_main(*args), 0)
        self.assertTrue(record.is_file() and sidecar.is_file())
        self.assertEqual(self.run_main(*args), 2)  # 이미 있는 파일은 덮어쓰지 않는다


class CaseLoadingTests(unittest.TestCase):
    def test_bad_case_files_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            case_dir = make_case_dir(tmp)
            meta = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
            for changes in ({"case_id": "Bad Id"}, {"case_id": "dummy-calc\n"}, {"f2p_total": 0}, {"public_test_files": []},
                            {"public_test_files": ["../x.py"]}, {"public_test_files": ["tests/missing.py"]},
                            {"extra": 1}):
                with self.subTest(changes):
                    (case_dir / "case.json").write_text(json.dumps(dict(meta, **changes)), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        m2_run.load_case(case_dir)


if __name__ == "__main__":
    unittest.main()
