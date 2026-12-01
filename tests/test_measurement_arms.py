"""측정 팔(skill / none / concise)과 Claude 산출물 검사 경로 시험. 모델을 호출하지 않는다.

팔이 지켜지는지는 실제 모델 실행의 init 이벤트로만 확정할 수 있다. 여기서는 합성 이벤트로
실행기가 그 이벤트를 읽고 판정하는 규칙만 고정한다.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import run_eval  # noqa: E402
import simulate_eval  # noqa: E402

CASE = {"skill": "rhel-cve", "id": "rhel-cve-x", "request": "가상 요청입니다. 충분히 긴 요청 문장.",
        "required": ["결과"], "forbidden": [], "max_chars": 4000}


def init_event(skills):
    return json.dumps({"type": "system", "subtype": "init", "skills": skills})


def cases_file(directory):
    doc = {"schema_version": 1,
           "cases": [{**CASE, "skill": name, "id": f"{name}-x"} for name in simulate_eval.skill_names()]}
    path = Path(directory) / "cases.json"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return path


def good_run(**extra):
    return {"exit_code": 0, "output": "결과입니다.", "stderr_tail": "", "seconds": 0,
            "artifacts": [], "artifact_error": None,
            "selection_trace": {"status": "disabled", "reason": "x"}, **extra}


class ArmPrompt(unittest.TestCase):
    def test_skill_arm_prompt_is_unchanged(self):
        self.assertIn("Skill tool to load myway:rhel-cve", run_eval.build_prompt(CASE, platform="claude"))
        self.assertEqual(run_eval.build_prompt(CASE, platform="claude"),
                         run_eval.build_prompt(CASE, platform="claude", arm="skill"))

    def test_off_arms_never_ask_for_a_skill(self):
        for arm in ("none", "concise"):
            for platform in ("claude", "codex", "grok", None):
                with self.subTest(arm=arm, platform=platform):
                    prompt = run_eval.build_prompt(CASE, platform=platform, arm=arm)
                    for forbidden in ("Skill tool", "SKILL.md", "myway", "스킬"):
                        self.assertNotIn(forbidden, prompt)
                    self.assertTrue(prompt.endswith(CASE["request"]))

    def test_concise_arm_adds_only_the_brevity_line(self):
        none = run_eval.build_prompt(CASE, platform="claude", arm="none")
        concise = run_eval.build_prompt(CASE, platform="claude", arm="concise")
        self.assertEqual(concise, run_eval.CONCISE_INSTRUCTION + "\n" + none)
        self.assertNotIn(run_eval.CONCISE_INSTRUCTION, none)

    def test_unknown_arm_is_rejected(self):
        with self.assertRaises(ValueError):
            run_eval.build_prompt(CASE, platform="claude", arm="both")

    def test_instruction_hash_is_recorded_only_for_the_concise_arm(self):
        self.assertEqual(run_eval.arm_instruction_sha256("concise"),
                         hashlib.sha256(run_eval.CONCISE_INSTRUCTION.encode("utf-8")).hexdigest())
        self.assertIsNone(run_eval.arm_instruction_sha256("none"))
        self.assertIsNone(run_eval.arm_instruction_sha256("skill"))


class ArmEnvironment(unittest.TestCase):
    def test_off_arm_drops_the_plugin_dir_and_skill_copies(self):
        # Windows의 codex 작업 폴더 준비는 icacls로 CodexSandboxUsers 그룹에 권한을 준다. CI에는 그 그룹이 없다.
        with mock.patch.dict("os.environ", {"MYWAY_SKILLS_DISABLE": ""}), \
             mock.patch.object(run_eval.subprocess, "run", return_value=mock.Mock(returncode=0)):
            on = run_eval.platform_command("claude", "hi")
            off = run_eval.platform_command("claude", "hi", skills=False)
            self.assertIn("--plugin-dir", on)
            self.assertNotIn("--plugin-dir", off)
            for platform in ("codex", "grok"):
                workdir = run_eval.prepare_workdir(platform, skills=False)
                try:
                    self.assertEqual(list(workdir.iterdir()), [])
                finally:
                    import shutil
                    shutil.rmtree(workdir, ignore_errors=True)

    def test_skills_off_covers_arm_and_environment(self):
        with mock.patch.dict("os.environ", {"MYWAY_SKILLS_DISABLE": ""}):
            self.assertFalse(run_eval.skills_off("skill"))
            self.assertTrue(run_eval.skills_off("none"))
            self.assertTrue(run_eval.skills_off("concise"))
        with mock.patch.dict("os.environ", {"MYWAY_SKILLS_DISABLE": "1"}):
            self.assertTrue(run_eval.skills_off("skill"))


class ArmVerification(unittest.TestCase):
    def check(self, arm, names, platform="claude"):
        text = "" if names is None else init_event(names)
        with mock.patch.dict("os.environ", {"MYWAY_SKILLS_DISABLE": ""}):
            return run_eval.arm_verification(platform, arm, text)

    def test_skill_arm_needs_myway_skills_in_init(self):
        self.assertTrue(self.check("skill", ["myway:rhel-cve", "figma:figma-use"])["arm_verified"])
        self.assertFalse(self.check("skill", ["figma:figma-use"])["arm_verified"])

    def test_off_arms_must_not_have_myway_skills_in_init(self):
        for arm in ("none", "concise"):
            with self.subTest(arm=arm):
                self.assertTrue(self.check(arm, ["figma:figma-use"])["arm_verified"])
                self.assertFalse(self.check(arm, ["myway:rhel-cve"])["arm_verified"])

    def test_other_plugin_skills_do_not_count(self):
        # 사용자 수준의 다른 플러그인 스킬은 어느 팔에서도 로드된다. 접두사가 myway:일 때만 센다.
        result = self.check("none", ["myway-like:x", "mywayx:y", "design:ux-copy"])
        self.assertTrue(result["arm_verified"])
        self.assertEqual(result["init_myway_skills"], 0)

    def test_missing_init_is_unverified_not_false(self):
        self.assertIsNone(self.check("skill", None)["arm_verified"])
        self.assertIsNone(run_eval.arm_verification("claude", "skill", "not json\n[]\n")["arm_verified"])
        self.assertIsNone(run_eval.arm_verification("claude", "skill", json.dumps(
            {"type": "system", "subtype": "init"}))["arm_verified"])

    def test_other_platforms_are_unverified(self):
        for platform in ("codex", "grok"):
            self.assertIsNone(self.check("none", ["myway:x"], platform=platform)["arm_verified"])

    def test_run_case_reports_the_arm_and_verification(self):
        stdout = init_event(["figma:figma-use"]) + "\n" + json.dumps({"type": "result", "result": "결과입니다."})
        process = subprocess.CompletedProcess([], 0, stdout=stdout, stderr="")
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(run_eval.process_control, "run", return_value=process) as call, \
             mock.patch.object(run_eval, "prepare_workdir", return_value=Path(tmp) / "work") as prepare:
            result = run_eval.run_case(CASE, "claude", 5, arm="concise")
        self.assertEqual(result["arm"], "concise")
        self.assertTrue(result["arm_verified"])
        self.assertIsNone(result["installed_skill_sha256"])
        self.assertFalse(result["installed_skill_mismatch"])
        self.assertEqual(result["selection_trace"]["status"], "disabled")
        self.assertIs(prepare.call_args.kwargs["skills"], False)
        command = call.call_args.args[0]
        self.assertNotIn("--plugin-dir", command)
        self.assertIn(run_eval.CONCISE_INSTRUCTION, command[command.index("-p") + 1])

    def test_run_case_flags_an_off_arm_that_still_loaded_myway(self):
        stdout = init_event(["myway:rhel-cve"]) + "\n" + json.dumps({"type": "result", "result": "결과입니다."})
        process = subprocess.CompletedProcess([], 0, stdout=stdout, stderr="")
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(run_eval.process_control, "run", return_value=process), \
             mock.patch.object(run_eval, "prepare_workdir", return_value=Path(tmp) / "work"):
            result = run_eval.run_case(CASE, "claude", 5, arm="none")
        self.assertFalse(result["arm_verified"])


class ArmSummary(unittest.TestCase):
    def run_main(self, tmp, *extra, run=None, platform="claude"):
        source, out = cases_file(tmp), Path(tmp) / f"out-{len(list(Path(tmp).iterdir()))}"
        with mock.patch.object(run_eval, "run_case", return_value=run or good_run()) as call:
            status = run_eval.main(["--cases", str(source), "--only", "rhel-cve", "--platform", platform,
                                    "--max-calls", "1", "--out", str(out), *extra])
        return status, json.loads((out / "summary.json").read_text(encoding="utf-8")), call

    def test_case_file_hash_is_the_same_in_every_arm(self):
        with tempfile.TemporaryDirectory() as tmp:
            summaries = {}
            for arm in run_eval.ARMS:
                _, summaries[arm], call = self.run_main(tmp, "--arm", arm)
                if arm == "skill":
                    self.assertNotIn("arm", call.call_args.kwargs)
                else:
                    self.assertEqual(call.call_args.kwargs["arm"], arm)
            hashes = {s["case_file_sha256"] for s in summaries.values()}
            manifests = {json.dumps(s["input_manifest"], sort_keys=True) for s in summaries.values()}
            self.assertEqual(len(hashes), 1)
            self.assertEqual(len(manifests), 1)
            self.assertEqual({a: s["arm"] for a, s in summaries.items()}, {a: a for a in run_eval.ARMS})
            self.assertEqual([s["skills_disabled"] for s in summaries.values()], [False, True, True])
            self.assertEqual(summaries["concise"]["arm_instruction"], run_eval.CONCISE_INSTRUCTION)
            self.assertIsNone(summaries["none"]["arm_instruction_sha256"])
            self.assertEqual(summaries["concise"]["cases"][0]["runs"][0]["arm"], "concise")

    def test_default_arm_is_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, summary, call = self.run_main(tmp)
        self.assertEqual(summary["arm"], "skill")
        self.assertNotIn("--arm", summary["original_command"])
        self.assertNotIn("arm", call.call_args.kwargs)

    def test_arm_is_carried_by_the_rerun_command_only_when_not_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, summary, _ = self.run_main(tmp, "--arm", "concise")
        for command in (summary["original_command"], summary["rerun_command"]):
            self.assertEqual(command[command.index("--arm") + 1], "concise")

    def test_unverified_arm_never_counts_as_an_auto_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, summary, _ = self.run_main(tmp, "--arm", "none", run=good_run(arm_verified=False, arm="none"))
        recorded = summary["cases"][0]["runs"][0]
        self.assertIsNone(recorded["passed_auto_checks"])
        self.assertIs(recorded["arm_verified"], False)
        with tempfile.TemporaryDirectory() as tmp:
            _, summary, _ = self.run_main(tmp, "--arm", "none", run=good_run(arm_verified=True, arm="none"))
        self.assertTrue(summary["cases"][0]["runs"][0]["passed_auto_checks"])

    def test_arm_with_auto_select_is_refused(self):
        with self.assertRaises(SystemExit):
            run_eval.main(["--auto-select", "--platform", "codex", "--arm", "none", "--dry-run"])

    def test_dry_run_prints_the_arm_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = cases_file(tmp)
            self.assertEqual(run_eval.main(["--cases", str(source), "--arm", "concise", "--platform", "claude",
                                            "--dry-run"]), 0)


class ClaudeArtifacts(unittest.TestCase):
    def test_artifact_mode_uses_accept_edits_not_a_bypass(self):
        plain = run_eval.platform_command("claude", "hi")
        self.assertNotIn("--permission-mode", plain)
        command = run_eval.platform_command("claude", "hi", artifacts=True)
        self.assertEqual(command[command.index("--permission-mode") + 1], "acceptEdits")
        for flag in ("--dangerously-skip-permissions", "--allow-dangerously-skip-permissions"):
            self.assertNotIn(flag, command)
        self.assertNotIn("bypassPermissions", command)
        # 스킬 없는 팔에서도 같은 권한 모드다.
        off = run_eval.platform_command("claude", "hi", skills=False, artifacts=True)
        self.assertEqual(off[off.index("--permission-mode") + 1], "acceptEdits")
        self.assertNotIn("--plugin-dir", off)

    def test_other_platforms_ignore_the_artifact_flag(self):
        self.assertEqual(run_eval.platform_command("codex", "hi", artifacts=True),
                         run_eval.platform_command("codex", "hi"))

    def test_run_case_passes_artifact_mode_to_claude_only_with_an_artifact_dir(self):
        process = subprocess.CompletedProcess([], 0, stdout="", stderr="")
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(run_eval.process_control, "run", return_value=process) as call, \
             mock.patch.object(run_eval, "prepare_workdir", return_value=Path(tmp) / "work"):
            run_eval.run_case(CASE, "claude", 5)
            self.assertNotIn("--permission-mode", call.call_args.args[0])
            run_eval.run_case(CASE, "claude", 5, artifact_dir=Path(tmp) / "artifacts")
            self.assertIn("--permission-mode", call.call_args.args[0])

    def test_main_accepts_inspect_artifacts_for_claude(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, out = cases_file(tmp), Path(tmp) / "out"
            run = good_run(selection_trace={"status": "loaded", "skills": ["rhel-cve"], "reason": "x"})
            with mock.patch.object(run_eval, "run_case", return_value=run) as call:
                status = run_eval.main(["--cases", str(source), "--only", "rhel-cve", "--platform", "claude",
                                        "--max-calls", "1", "--out", str(out), "--inspect-artifacts"])
            self.assertEqual(status, 0)
            self.assertIsNotNone(call.call_args.kwargs["artifact_dir"])

    def test_required_file_cases_still_need_inspection(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "cases.json"
            doc = {"schema_version": 1, "cases": [
                {**CASE, "skill": name, "id": f"{name}-x",
                 **({"artifact_policy": "required", "expected_extensions": [".docx"]} if name == "office-docs" else {})}
                for name in simulate_eval.skill_names()]}
            source.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(run_eval.main(["--cases", str(source), "--only", "office-docs", "--platform", "claude",
                                            "--max-calls", "1", "--out", str(Path(tmp) / "out")]), 1)


if __name__ == "__main__":
    unittest.main()
