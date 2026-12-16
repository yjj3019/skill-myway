import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import doctor
from install_skills import install


class DoctorTests(unittest.TestCase):
    def test_all_found_returns_zero(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(doctor.shutil, "which", return_value="/usr/bin/claude"):
            target = Path(tmp) / ".claude" / "skills"
            install(target)
            self.assertEqual(doctor.run(["claude"], home=tmp), 0)
            (target / "writing" / "SKILL.md").unlink()
            self.assertEqual(doctor.run(["claude"], home=tmp), 1)

    def test_missing_executable_reports_need_and_hint(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(doctor.shutil, "which", return_value="/usr/bin/claude"):
            with mock.patch.object(doctor.shutil, "which", return_value=None) as which:
                self.assertEqual(doctor.run(["claude"], home=tmp), 1)
            which.assert_called_once()
            (Path(tmp) / "skills" / "myway").mkdir(parents=True)

    def test_missing_directory_returns_one(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(doctor.shutil, "which", return_value="/usr/bin/grok"):
            self.assertEqual(doctor.run(["grok"], home=tmp), 1)

    def test_check_fields_are_name_found_need_hint(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(doctor.shutil, "which", return_value=None):
            check = doctor.checks_for("codex", home=tmp)[0]
            self.assertEqual(check.name, "codex 실행 파일")
            self.assertFalse(check.found)
            self.assertTrue(check.need)
            self.assertTrue(check.hint)

    def test_platform_filter_selects_only_one(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(doctor.shutil, "which", side_effect=[None, "/usr/bin/codex"]):
            (Path(tmp) / "skills" / "myway").mkdir(parents=True)
            self.assertEqual(doctor.run(["claude"], home=tmp), 1)
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(doctor.shutil, "which", return_value="/usr/bin/codex"):
            install(Path(tmp) / ".agents" / "skills")
            self.assertEqual(doctor.run(["codex"], home=tmp), 0)
            self.assertFalse(doctor.checks_for("grok", home=tmp)[1].found)


class PluginInstallAndAbsentPlatforms(unittest.TestCase):
    """독립 감사 P0-18."""

    def test_marketplace_plugin_record_counts_as_skills_installed(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(doctor.shutil, "which", return_value="/usr/bin/claude"):
            record = Path(tmp) / ".claude" / "plugins" / "installed_plugins.json"
            record.parent.mkdir(parents=True)
            self.assertEqual(doctor.run(["claude"], home=tmp), 1)  # 기록 없음: 실패
            record.write_text('{"plugins": {"myway@skill-myway": []}}', encoding="utf-8")
            self.assertEqual(doctor.run(["claude"], home=tmp), 0)

    def test_unrelated_plugin_record_does_not_count(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(doctor.shutil, "which", return_value="/usr/bin/claude"):
            record = Path(tmp) / ".claude" / "plugins" / "installed_plugins.json"
            record.parent.mkdir(parents=True)
            record.write_text('{"plugins": {"other@market": []}}', encoding="utf-8")
            self.assertEqual(doctor.run(["claude"], home=tmp), 1)

    def test_all_mode_skips_platform_with_no_cli_and_no_skills_but_explicit_does_not(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(doctor.shutil, "which", return_value=None):
            self.assertEqual(doctor.run(["grok"], home=tmp, skip_absent=True), 0)
            self.assertEqual(doctor.run(["grok"], home=tmp), 1)

    def test_all_mode_still_fails_when_cli_present_but_skills_missing(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(doctor.shutil, "which", return_value="/usr/bin/grok"):
            self.assertEqual(doctor.run(["grok"], home=tmp, skip_absent=True), 1)


if __name__ == "__main__":
    unittest.main()
