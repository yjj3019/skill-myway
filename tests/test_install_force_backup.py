import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import install_skills  # noqa: E402


def make_source(tmp):
    source = Path(tmp) / "source"
    skill = source / "sample"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: sample\ndescription: x\n---\nnew", encoding="utf-8")
    (skill / "LICENSE").write_text("MIT", encoding="utf-8")
    return source


class ForceKeepsUserFiles(unittest.TestCase):
    def test_force_preserves_user_edits_in_hidden_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = make_source(tmp)
            dest = Path(tmp) / "home" / "skills"
            install_skills.BACKUPS.clear()
            with mock.patch.object(install_skills, "SRC", source):
                install_skills.install(dest)
                (dest / "sample" / "my-notes.md").write_text("사용자 메모", encoding="utf-8")
                (dest / "sample" / "SKILL.md").write_text("사용자가 고침", encoding="utf-8")
                done, _ = install_skills.install(dest, force=True)
            self.assertEqual(done, ["sample"])
            self.assertFalse((dest / "sample" / "my-notes.md").exists())
            self.assertEqual(len(install_skills.BACKUPS), 1)
            kept = Path(install_skills.BACKUPS[0])
            self.assertEqual((kept / "my-notes.md").read_text(encoding="utf-8"), "사용자 메모")
            self.assertEqual((kept / "SKILL.md").read_text(encoding="utf-8"), "사용자가 고침")
            # 백업은 점으로 시작하는 숨김 폴더라 스킬 목록(설치 폴더 바로 아래의 일반 폴더)에 잡히지 않는다
            self.assertEqual(sorted(p.name for p in dest.iterdir() if not p.name.startswith(".")), ["sample"])
            self.assertEqual(kept.parent.parent.name, ".myway-backups")

    def test_first_install_with_force_makes_no_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = make_source(tmp)
            dest = Path(tmp) / "home" / "skills"
            install_skills.BACKUPS.clear()
            with mock.patch.object(install_skills, "SRC", source):
                install_skills.install(dest, force=True)
            self.assertEqual(install_skills.BACKUPS, [])

    def test_failed_force_install_restores_previous_and_makes_no_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = make_source(tmp)
            dest = Path(tmp) / "home" / "skills"
            install_skills.BACKUPS.clear()
            with mock.patch.object(install_skills, "SRC", source):
                install_skills.install(dest)
                (dest / "sample" / "my-notes.md").write_text("메모", encoding="utf-8")
                real = Path.rename

                def failing(self, target):
                    if self.name == "new":
                        raise OSError("주입된 실패")
                    return real(self, target)

                with mock.patch.object(Path, "rename", failing):
                    with self.assertRaises(OSError):
                        install_skills.install(dest, force=True)
            self.assertEqual((dest / "sample" / "my-notes.md").read_text(encoding="utf-8"), "메모")
            self.assertEqual(install_skills.BACKUPS, [])


if __name__ == "__main__":
    unittest.main()
