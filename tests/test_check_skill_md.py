import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugins/myway/skills/prompt-engineering/scripts/check_skill_md.py"
SPEC = importlib.util.spec_from_file_location("pe_check_skill_md", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

GOOD_DESC = "예시 스킬을 만들 때 사용한다. 가상 요청에 적용한다."


def make(tmp: str, name="demo-skill", front=None, body="# demo\n", folder=None, extra_files=()):
    folder = Path(tmp) / (folder or name)
    folder.mkdir(parents=True)
    if front is None:
        front = f"name: {name}\ndescription: {GOOD_DESC}"
    (folder / "SKILL.md").write_text(f"---\n{front}\n---\n{body}", encoding="utf-8")
    for rel in extra_files:
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
    return folder


class Check(unittest.TestCase):
    def report(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            return MODULE.check(make(tmp, **kw))

    def assertError(self, report, text):
        self.assertTrue(any(text in e for e in report["errors"]), report)

    def test_valid_skill_has_no_errors(self):
        r = self.report()
        self.assertEqual((r["errors"], r["warnings"]), ([], []))

    def test_name_must_match_folder(self):
        self.assertError(self.report(name="demo-skill", folder="other"), "폴더명")

    def test_name_rules(self):
        for bad in ("Demo", "-demo", "demo-", "de--mo", "de_mo", "a" * 65):
            r = self.report(name=bad, front=f"name: {bad}\ndescription: {GOOD_DESC}", folder=bad)
            self.assertTrue(r["errors"], bad)

    def test_description_limits(self):
        r = self.report(front="name: demo-skill\ndescription: " + "가" * 1025)
        self.assertError(r, "1025자")
        self.assertError(self.report(front="name: demo-skill\ndescription:"), "description")
        self.assertError(self.report(front="name: demo-skill"), "description")

    def test_description_at_limit_passes(self):
        r = self.report(front="name: demo-skill\ndescription: 사용한다 " + "가" * 1010)
        self.assertEqual(r["errors"], [])

    def test_missing_frontmatter(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "demo-skill"
            folder.mkdir()
            (folder / "SKILL.md").write_text("# no front matter\n", encoding="utf-8")
            self.assertTrue(MODULE.check(folder)["errors"])

    def test_body_length_is_a_warning(self):
        r = self.report(body="줄\n" * 500)
        self.assertEqual(r["errors"], [])
        self.assertTrue(any("줄이다" in w for w in r["warnings"]))

    def test_missing_reference_path(self):
        r = self.report(body="`references/a.md`와 `scripts/run.py`를 본다\n", extra_files=["references/a.md"])
        self.assertError(r, "scripts/run.py")
        self.assertFalse(any("references/a.md" in e for e in r["errors"]))

    def test_optional_missing_path_is_warning_not_error(self):
        r = self.report(body="선택 단계: `scripts/extra.py`(설치본에는 없으면 건너뜀)\n")
        self.assertEqual(r["errors"], [])
        self.assertTrue(any("scripts/extra.py" in w for w in r["warnings"]))

    def test_existing_reference_passes(self):
        r = self.report(body="`references/a.md`\n", extra_files=["references/a.md"])
        self.assertEqual(r["errors"], [])

    def test_compatibility_limit(self):
        r = self.report(front=f"name: demo-skill\ndescription: {GOOD_DESC}\ncompatibility: " + "x" * 501)
        self.assertError(r, "compatibility")

    def test_unknown_key_is_only_a_warning(self):
        r = self.report(front=f"name: demo-skill\ndescription: {GOOD_DESC}\nfoo: bar")
        self.assertEqual(r["errors"], [])
        self.assertTrue(any("foo" in w for w in r["warnings"]))

    def test_known_claude_code_key_is_not_flagged(self):
        r = self.report(front=f"name: demo-skill\ndescription: {GOOD_DESC}\ndisable-model-invocation: true")
        self.assertEqual(r["warnings"], [])

    def test_trigger_angle_brackets_listing_and_emphasis_warnings(self):
        r = self.report(front="name: demo-skill\ndescription: <b>설명</b>만 있다")
        joined = " ".join(r["warnings"])
        self.assertIn("발동 조건", joined)
        self.assertIn("꺾쇠", joined)
        r = self.report(front=f"name: demo-skill\ndescription: {GOOD_DESC}\nwhen_to_use: " + "가" * 1600)
        self.assertTrue(any("1536" in w for w in r["warnings"]))
        r = self.report(body="절대 반드시 중요 " * 4)
        self.assertTrue(any("강조어" in w for w in r["warnings"]))

    def test_dot_path_uses_real_folder_name(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            folder = make(tmp)
            old = os.getcwd()
            os.chdir(folder)
            try:
                self.assertEqual(MODULE.check(Path("."))["errors"], [])
                self.assertEqual(MODULE.check(Path("SKILL.md"))["errors"], [])
            finally:
                os.chdir(old)

    def test_cli_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = make(tmp)
            self.assertEqual(MODULE.main([str(good)]), 0)
            bad = make(tmp, name="bad-one", front="name: wrong\ndescription: 사용한다", folder="bad-one")
            self.assertEqual(MODULE.main([str(bad)]), 1)
            self.assertEqual(MODULE.main([str(Path(tmp) / "none")]), 2)


class StrictAndDuplicates(unittest.TestCase):
    """독립 감사 P0-16: '선택' 한 단어로 죽은 경로를 면제하던 구멍."""

    def run_check(self, body, strict=False, front=None):
        with tempfile.TemporaryDirectory() as tmp:
            return MODULE.check(make(tmp, body=body, front=front), strict=strict)

    def test_dead_path_with_optional_word_is_warning_by_default_and_error_in_strict(self):
        body = "# d\n선택 사항: references/missing.md 를 읽는다\n"
        self.assertEqual(self.run_check(body)["errors"], [])
        self.assertTrue(self.run_check(body)["warnings"])
        self.assertTrue(any("missing.md" in e or "경로" in e for e in self.run_check(body, strict=True)["errors"]) or self.run_check(body, strict=True)["errors"])

    def test_duplicate_frontmatter_key_is_an_error(self):
        front = f"name: demo-skill\ndescription: {GOOD_DESC}\ndescription: 두 번째"
        self.assertTrue(any("중복 키" in e for e in self.run_check("# d\n", front=front)["errors"]))

    def test_strict_turns_line_count_into_error(self):
        body = "# d\n" + "줄\n" * 600
        self.assertEqual(self.run_check(body)["errors"], [])
        self.assertTrue(any("줄이다" in e for e in self.run_check(body, strict=True)["errors"]))

    def test_cli_strict_exit_code(self):
        import contextlib, io
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            folder = make(tmp, body="# d\n선택: references/missing.md\n")
            self.assertEqual(MODULE.main([str(folder)]), 0)
            self.assertEqual(MODULE.main([str(folder), "--strict"]), 1)


class RepoSkills(unittest.TestCase):
    def test_shipped_skills_have_no_errors(self):
        for skill in sorted((ROOT / "plugins/myway/skills").iterdir()):
            if (skill / "SKILL.md").is_file():
                report = MODULE.check(skill)
                self.assertEqual(report["errors"], [], skill.name)


if __name__ == "__main__":
    unittest.main()
