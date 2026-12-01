import io
import json
import re
import sys
import tempfile
import unittest
import zipfile
from unittest import mock
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import install_skills  # noqa: E402
import package_skill  # noqa: E402
import validate_repo  # noqa: E402
import check_office  # noqa: E402

VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
SKILLS_DIR = ROOT / "plugins/myway/skills"


def skills():
    return sorted(p for p in SKILLS_DIR.iterdir() if (p / "SKILL.md").is_file())


class PackageAllSkills(unittest.TestCase):
    def test_batch_checks_later_target_before_publishing_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            existing = Path(tmp) / f"myway-code-review-{VERSION}.zip"
            existing.write_bytes(b"existing")
            args = ["--out", tmp, "--skill", "writing"]
            self.assertEqual(package_skill.main(args + ["code-review"]), 1)
            self.assertEqual(package_skill.main(args + ["writing"]), 1)
            self.assertEqual(list(Path(tmp).iterdir()), [existing])
            self.assertEqual(existing.read_bytes(), b"existing")

    def test_interrupted_zip_write_can_be_retried(self):
        write = zipfile.ZipFile.writestr
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            skill = SKILLS_DIR / "writing"
            def fail_after_header(archive, info, data):
                write(archive, info, data)
                raise OSError("write interrupted")
            with mock.patch.object(zipfile.ZipFile, "writestr", fail_after_header):
                with self.assertRaisesRegex(OSError, "write interrupted"):
                    package_skill.build(skill, out, VERSION)
            self.assertEqual(list(out.iterdir()), [])
            archive, _, _ = package_skill.build(skill, out, VERSION)
            with zipfile.ZipFile(archive) as result:
                self.assertIsNone(result.testzip())

    def test_package_excludes_hidden_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "example"
            (skill / ".private").mkdir(parents=True)
            (skill / "SKILL.md").write_text("example", encoding="utf-8")
            (skill / ".private" / "not-for-package.txt").write_text("fixture", encoding="utf-8")
            dest, _, _ = package_skill.build(skill, Path(tmp) / "out", VERSION)
            with zipfile.ZipFile(dest) as archive:
                self.assertNotIn("example/.private/not-for-package.txt", archive.namelist())

    def test_package_does_not_overwrite_existing_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            out.mkdir()
            target = out / f"myway-writing-{VERSION}.zip"
            target.write_bytes(b"preserve me")
            with self.assertRaises(FileExistsError):
                package_skill.build(SKILLS_DIR / "writing", out, VERSION)
            self.assertEqual(target.read_bytes(), b"preserve me")

    def test_skill_selection_rejects_linked_directory(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "skills"
            skill = root / "example"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("example", encoding="utf-8")
            with mock.patch.object(package_skill, "SKILLS", root), \
                    mock.patch.object(Path, "is_symlink", autospec=True,
                                      side_effect=lambda path: path.name == "example"):
                with self.assertRaises(ValueError):
                    package_skill.skill_dirs(["all"])

    def test_skill_selection_rejects_parent_directory(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "skills"
            root.mkdir()
            outside = Path(d) / "outside"
            outside.mkdir()
            (outside / "SKILL.md").write_text("example", encoding="utf-8")
            with mock.patch.object(package_skill, "SKILLS", root):
                with self.assertRaises(SystemExit):
                    package_skill.skill_dirs(["../outside"])

    def test_package_rejects_linked_files(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "example"
            skill.mkdir()
            (skill / "SKILL.md").write_text("example", encoding="utf-8")
            (skill / "untrusted.txt").write_text("content", encoding="utf-8")
            with mock.patch.object(Path, "is_symlink", autospec=True,
                                   side_effect=lambda path: path.name == "untrusted.txt"):
                with self.assertRaises(ValueError):
                    package_skill.build(skill, Path(d) / "out", VERSION)
            self.assertFalse((Path(d) / "out").exists())

    def test_standard_mit_declarations_with_comments_are_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "example"
            skill.mkdir()
            original = (SKILLS_DIR / "document-authoring/LICENSE").read_bytes()
            (skill / "LICENSE").write_bytes(original)
            for index, value in enumerate(("MIT", "'MIT' # note", '"MIT" # note', "MIT # note")):
                (skill / "SKILL.md").write_text(f"---\nname: example\nlicense: {value}\n---\n", encoding="utf-8")
                dest, _, _ = package_skill.build(skill, Path(d) / f"out-{index}", VERSION)
                with zipfile.ZipFile(dest) as archive:
                    self.assertEqual(archive.read("example/LICENSE"), original)

    def test_unsupported_license_expression_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "example"
            skill.mkdir()
            (skill / "LICENSE").write_bytes((SKILLS_DIR / "document-authoring/LICENSE").read_bytes())
            for value in ("MIT OR Apache-2.0", '"MIT OR Apache-2.0"', "", "''", '""'):
                (skill / "SKILL.md").write_text(f"---\nname: example\nlicense: {value}\n---\n", encoding="utf-8")
                with self.subTest(value=value), self.assertRaises(ValueError):
                    package_skill.build(skill, Path(d) / "out", VERSION)

    def test_duplicate_license_declarations_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "example"
            skill.mkdir()
            (skill / "SKILL.md").write_text(
                "---\nname: example\nlicense: MIT\nlicense: Apache-2.0\n---\n", encoding="utf-8")
            (skill / "LICENSE").write_bytes((SKILLS_DIR / "document-authoring/LICENSE").read_bytes())
            with self.assertRaises(ValueError):
                package_skill.build(skill, Path(d) / "out", VERSION)

    def test_package_keeps_checked_license_if_source_is_removed(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "example"
            skill.mkdir()
            (skill / "SKILL.md").write_text("---\nname: example\nlicense: MIT\n---\n", encoding="utf-8")
            license_file = skill / "LICENSE"
            original = (SKILLS_DIR / "document-authoring/LICENSE").read_bytes()
            license_file.write_bytes(original)
            resolve = package_skill.skill_license
            def remove_after_validation(*args):
                result = resolve(*args)
                license_file.unlink()
                return result
            with mock.patch.object(package_skill, "skill_license", side_effect=remove_after_validation):
                dest, _, _ = package_skill.build(skill, Path(d) / "out", VERSION)
            with zipfile.ZipFile(dest) as archive:
                self.assertEqual(archive.read("example/LICENSE"), original)

    def test_package_keeps_the_skill_declaration_that_was_checked(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "example"
            skill.mkdir()
            instruction = skill / "SKILL.md"
            original = b"---\nname: example\nlicense: MIT\n---\n"
            instruction.write_bytes(original)
            (skill / "LICENSE").write_bytes((SKILLS_DIR / "document-authoring/LICENSE").read_bytes())
            resolve = package_skill.skill_license
            def change_declaration(*args):
                result = resolve(*args)
                instruction.write_bytes(original.replace(b"MIT", b"Apache-2.0"))
                return result
            with mock.patch.object(package_skill, "skill_license", side_effect=change_declaration):
                dest, _, _ = package_skill.build(skill, Path(d) / "out", VERSION)
            with zipfile.ZipFile(dest) as archive:
                self.assertEqual(archive.read("example/SKILL.md"), original)

    def test_mit_check_rejects_missing_owner_and_modified_terms(self):
        original = (SKILLS_DIR / "document-authoring/LICENSE").read_bytes()
        package_skill.validate_mit_text(original.replace(b"\n", b"\r\n"))
        for altered in (original.replace(b"skill-myway contributors", b""),
                        original.replace(b"substantial portions", b"selected portions")):
            with self.subTest(altered=altered), self.assertRaises(ValueError):
                package_skill.validate_mit_text(altered)

    def test_declared_mit_requires_complete_license_text(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "example"
            skill.mkdir()
            (skill / "LICENSE").write_text("MIT License\n", encoding="utf-8")
            for value in ("MIT", "'MIT'", '"MIT"', "MIT # comment", "'MIT' # comment", '"MIT" # comment'):
                (skill / "SKILL.md").write_text(f"---\nname: example\nlicense: {value}\n---\n", encoding="utf-8")
                with self.subTest(value=value), self.assertRaises(ValueError):
                    package_skill.build(skill, Path(d) / "out", VERSION)
            self.assertFalse((Path(d) / "out").exists())

    def test_package_contains_the_license_that_was_validated(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "example"
            skill.mkdir()
            (skill / "SKILL.md").write_text("---\nname: example\nlicense: MIT\n---\n", encoding="utf-8")
            source = skill / "LICENSE"
            original = (SKILLS_DIR / "document-authoring/LICENSE").read_bytes()
            source.write_bytes(original)
            resolve = package_skill.skill_license
            def mutate_after_validation(*args):
                result = resolve(*args)
                source.write_text("changed", encoding="utf-8")
                return result
            with mock.patch.object(package_skill, "skill_license", side_effect=mutate_after_validation):
                dest, _, _ = package_skill.build(skill, Path(d) / "out", VERSION)
            with zipfile.ZipFile(dest) as archive:
                self.assertEqual(archive.read("example/LICENSE"), original)

    def test_declared_mit_cannot_fall_back_to_apache(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "example"
            skill.mkdir()
            (skill / "SKILL.md").write_text("---\nname: example\nlicense: MIT\n---\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                package_skill.build(skill, Path(d) / "out", VERSION)
            self.assertFalse((Path(d) / "out").exists())

    def test_new_skills_include_mit_license(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("document-authoring", "visual-design"):
                dest, _, _ = package_skill.build(SKILLS_DIR / name, Path(d), VERSION)
                with zipfile.ZipFile(dest) as archive:
                    license_text = archive.read(f"{name}/LICENSE").decode("utf-8")
                    skill_text = archive.read(f"{name}/SKILL.md").decode("utf-8")
                self.assertTrue(license_text.startswith("MIT License\n"))
                self.assertIn("permission notice", license_text)
                self.assertEqual(validate_repo.frontmatter(skill_text).get("license"), "MIT")

    def test_empty_skill_license_cannot_be_packaged(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "example"
            skill.mkdir()
            (skill / "SKILL.md").write_text("example", encoding="utf-8")
            (skill / "LICENSE").write_text("", encoding="utf-8")
            with self.assertRaises(ValueError):
                package_skill.build(skill, Path(d) / "out", VERSION)
            self.assertFalse((Path(d) / "out").exists())

    def test_skill_specific_license_is_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "example"
            skill.mkdir()
            (skill / "SKILL.md").write_text("example", encoding="utf-8")
            (skill / "LICENSE").write_text("specific license", encoding="utf-8")
            dest, _, _ = package_skill.build(skill, Path(d) / "out", VERSION)
            with zipfile.ZipFile(dest) as archive:
                self.assertEqual(archive.namelist().count("example/LICENSE"), 1)
                self.assertEqual(archive.read("example/LICENSE"), b"specific license")

    def test_every_skill_builds_with_frontmatter(self):
        self.assertGreaterEqual(len(skills()), 12)
        with tempfile.TemporaryDirectory() as d:
            for skill in skills():
                dest, count, digest = package_skill.build(skill, Path(d), VERSION)
                self.assertTrue(dest.is_file())
                self.assertEqual(len(digest), 64)
                with zipfile.ZipFile(dest) as archive:
                    names = archive.namelist()
                    body = archive.read(f"{skill.name}/SKILL.md").decode("utf-8")
                    license_content = archive.read(f"{skill.name}/LICENSE")
                self.assertIn(f"{skill.name}/SKILL.md", names)
                expected_license = skill / "LICENSE" if (skill / "LICENSE").exists() else ROOT / "LICENSE"
                self.assertEqual(license_content, expected_license.read_bytes(), skill.name)
                self.assertEqual(count, len(names))
                front = validate_repo.frontmatter(body)
                self.assertIsNotNone(front)
                self.assertEqual(front.get("name"), skill.name)
                self.assertLessEqual(len(front.get("description", "")), 1024)
                self.assertLessEqual(body.count("\n") + 1, 500)
                for ref in re.findall(r"`((?:references|scripts)/[^`\s*]+\.\w+)`", body):
                    self.assertIn(f"{skill.name}/{ref}", names)

    def test_zip_excludes_junk(self):
        with tempfile.TemporaryDirectory() as d:
            for skill in skills():
                dest, _, _ = package_skill.build(skill, Path(d), VERSION)
                with zipfile.ZipFile(dest) as archive:
                    for name in archive.namelist():
                        self.assertNotIn("__pycache__", name)
                        self.assertFalse(Path(name).name.startswith("."), name)

    def test_build_is_reproducible(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            for skill in skills():
                _, _, first = package_skill.build(skill, Path(a), VERSION)
                _, _, second = package_skill.build(skill, Path(b), VERSION)
                self.assertEqual(first, second, skill.name)

    def test_zip_entries_are_safe(self):
        with tempfile.TemporaryDirectory() as d:
            for skill in skills():
                dest, _, _ = package_skill.build(skill, Path(d), VERSION)
                with zipfile.ZipFile(dest) as archive:
                    for info in archive.infolist():
                        name = info.filename
                        posix = PurePosixPath(name)
                        self.assertFalse(posix.is_absolute(), name)
                        self.assertNotIn("..", posix.parts, name)
                        self.assertEqual(posix.parts[0], skill.name, name)
                        self.assertFalse(name.endswith("/"), name)
                        mode = (info.external_attr >> 16) & 0o170000
                        self.assertNotEqual(mode, 0o120000, name)

    def test_zip_extracts_to_loadable_skill(self):
        # 플랫폼이 ZIP을 풀어 쓰는 상황을 모든 스킬에 대해 흉내 낸다.
        with tempfile.TemporaryDirectory() as d:
            for skill in skills():
                dest, _, _ = package_skill.build(skill, Path(d), VERSION)
                extract = Path(d) / "unpacked" / skill.name
                with zipfile.ZipFile(dest) as archive:
                    archive.extractall(extract)
                base = extract / skill.name
                body = (base / "SKILL.md").read_text(encoding="utf-8")
                front = validate_repo.frontmatter(body)
                self.assertIsNotNone(front)
                self.assertEqual(front.get("name"), skill.name)
                for ref in re.findall(r"`((?:references|scripts)/[^`\s*]+\.\w+)`", body):
                    self.assertTrue((base / ref).is_file(), f"{skill.name}: {ref}")


class InstallTargets(unittest.TestCase):
    def test_windows_transient_publish_denial_is_retried_without_overwriting(self):
        staged = mock.Mock()
        staged.rename.side_effect = [PermissionError("busy"), None]
        with mock.patch.object(install_skills.os, "name", "nt"), \
                mock.patch.object(install_skills.time, "sleep") as pause:
            install_skills.publish_without_replacing(staged, "target")
        self.assertEqual(staged.rename.call_count, 2)
        pause.assert_called_once_with(0.2)

        staged.rename.reset_mock(side_effect=True)
        staged.rename.side_effect = FileExistsError("occupied")
        with mock.patch.object(install_skills.os, "name", "nt"), \
                mock.patch.object(install_skills.time, "sleep") as pause:
            with self.assertRaises(FileExistsError):
                install_skills.publish_without_replacing(staged, "target")
        self.assertEqual(staged.rename.call_count, 1)
        pause.assert_not_called()

        staged.rename.reset_mock(side_effect=True)
        staged.rename.side_effect = PermissionError("still denied")
        with mock.patch.object(install_skills.os, "name", "nt"), \
                mock.patch.object(install_skills.time, "sleep") as pause:
            with self.assertRaises(PermissionError):
                install_skills.publish_without_replacing(staged, "target")
        self.assertEqual(staged.rename.call_count, 3)
        self.assertEqual(pause.call_count, 2)

    def test_concurrent_empty_target_at_publication_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            skill = source / "sample"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("new", encoding="utf-8")
            dest = Path(tmp) / "dest"
            publish = install_skills.publish_without_replacing

            def publish_after_competitor(staged, target):
                target.mkdir()
                return publish(staged, target)

            with mock.patch.object(install_skills, "SRC", source), \
                    mock.patch.object(install_skills, "publish_without_replacing", publish_after_competitor):
                done, skipped = install_skills.install(dest)
            self.assertEqual(done, [])
            self.assertEqual(skipped, ["sample"])
            self.assertEqual(list((dest / "sample").iterdir()), [])

    def test_target_created_after_preflight_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            skill = source / "sample"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("new", encoding="utf-8")
            dest = Path(tmp) / "dest"
            mkdir = Path.mkdir

            def create_target_after_preflight(path, *args, **kwargs):
                result = mkdir(path, *args, **kwargs)
                if path == dest:
                    target = dest / "sample"
                    mkdir(target)
                    (target / "SKILL.md").write_text("other writer", encoding="utf-8")
                return result

            with mock.patch.object(install_skills, "SRC", source), \
                    mock.patch.object(Path, "mkdir", create_target_after_preflight):
                done, skipped = install_skills.install(dest)
            self.assertEqual(done, [])
            self.assertEqual(skipped, ["sample"])
            self.assertEqual((dest / "sample/SKILL.md").read_text(encoding="utf-8"), "other writer")

    def test_existing_target_removed_after_preflight_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            skill = source / "sample"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("new", encoding="utf-8")
            dest = Path(tmp) / "dest"
            target = dest / "sample"
            target.mkdir(parents=True)
            mkdir = Path.mkdir

            def remove_target_after_preflight(path, *args, **kwargs):
                if path == dest:
                    target.rmdir()
                return mkdir(path, *args, **kwargs)

            with mock.patch.object(install_skills, "SRC", source), \
                    mock.patch.object(Path, "mkdir", remove_target_after_preflight):
                done, skipped = install_skills.install(dest)
            self.assertEqual(done, [])
            self.assertEqual(skipped, ["sample"])
            self.assertFalse(target.exists())

    def test_install_failures_keep_previous_copy_and_allow_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "skills"
            skill = source / "sample"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("new")
            dest = Path(tmp) / "installed"
            target = dest / skill.name
            target.mkdir(parents=True)
            (target / "SKILL.md").write_text("original")
            rename = Path.rename
            def fail_publish(path, new):
                if path.name == "new":
                    raise OSError("publish interrupted")
                return rename(path, new)
            with mock.patch.object(install_skills, "SRC", source):
                for failure in (mock.patch.object(install_skills.shutil, "copytree", side_effect=OSError),
                                mock.patch.object(Path, "rename", fail_publish)):
                    with failure, self.assertRaises(OSError):
                        install_skills.install(dest, force=True)
                    self.assertEqual(list(dest.iterdir()), [target])
                    self.assertEqual((target / "SKILL.md").read_text(), "original")
                install_skills.install(dest, force=True)
                self.assertEqual((target / "SKILL.md").read_text(), "new")
                with self.assertRaises(ValueError):
                    install_skills.install(source, force=True)
                self.assertEqual((skill / "SKILL.md").read_text(), "new")

    def test_linked_source_does_not_replace_existing_skill(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "source/example"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("new", encoding="utf-8")
            (skill / "untrusted.txt").write_text("content", encoding="utf-8")
            target = Path(d) / "dest/example"
            target.mkdir(parents=True)
            (target / "SKILL.md").write_text("original", encoding="utf-8")
            with mock.patch.object(install_skills, "SRC", skill.parent), \
                    mock.patch.object(Path, "is_symlink", autospec=True,
                                      side_effect=lambda path: path.name == "untrusted.txt"):
                with self.assertRaises(ValueError):
                    install_skills.install(target.parent, force=True)
            self.assertEqual((target / "SKILL.md").read_text(encoding="utf-8"), "original")

    def test_license_directory_does_not_replace_existing_skill(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "source/example"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("example", encoding="utf-8")
            (skill / "LICENSE").mkdir()
            target = Path(d) / "dest/example"
            target.mkdir(parents=True)
            (target / "SKILL.md").write_text("original", encoding="utf-8")
            with mock.patch.object(install_skills, "SRC", skill.parent):
                with self.assertRaises(ValueError):
                    install_skills.install(target.parent, force=True)
            self.assertEqual((target / "SKILL.md").read_text(encoding="utf-8"), "original")

    def test_install_keeps_the_skill_declaration_that_was_checked(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "source/example"
            skill.mkdir(parents=True)
            instruction = skill / "SKILL.md"
            original = b"---\nname: example\nlicense: MIT\n---\n"
            instruction.write_bytes(original)
            (skill / "LICENSE").write_bytes((SKILLS_DIR / "document-authoring/LICENSE").read_bytes())
            resolve = install_skills.skill_license
            def change_declaration(*args):
                result = resolve(*args)
                instruction.write_bytes(original.replace(b"MIT", b"Apache-2.0"))
                return result
            with mock.patch.object(install_skills, "SRC", skill.parent), \
                    mock.patch.object(install_skills, "skill_license", side_effect=change_declaration):
                install_skills.install(Path(d) / "dest")
            self.assertEqual((Path(d) / "dest/example/SKILL.md").read_bytes(), original)

    def test_install_contains_the_license_that_was_validated(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "source/example"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("---\nname: example\nlicense: MIT\n---\n", encoding="utf-8")
            source = skill / "LICENSE"
            original = (SKILLS_DIR / "document-authoring/LICENSE").read_bytes()
            source.write_bytes(original)
            resolve = install_skills.skill_license
            def mutate_after_validation(*args):
                result = resolve(*args)
                source.write_text("changed", encoding="utf-8")
                return result
            with mock.patch.object(install_skills, "SRC", skill.parent), \
                    mock.patch.object(install_skills, "skill_license", side_effect=mutate_after_validation):
                install_skills.install(Path(d) / "dest")
            self.assertEqual((Path(d) / "dest/example/LICENSE").read_bytes(), original)

    def test_declared_mit_without_license_does_not_replace_existing(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "source/example"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("---\nname: example\nlicense: MIT\n---\n", encoding="utf-8")
            target = Path(d) / "dest/example"
            target.mkdir(parents=True)
            (target / "SKILL.md").write_text("original", encoding="utf-8")
            with mock.patch.object(install_skills, "SRC", skill.parent):
                with self.assertRaises(ValueError):
                    install_skills.install(target.parent, force=True)
            self.assertEqual((target / "SKILL.md").read_text(encoding="utf-8"), "original")

    def test_empty_skill_license_does_not_replace_existing_skill(self):
        with tempfile.TemporaryDirectory() as d:
            skill = Path(d) / "source/example"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("new", encoding="utf-8")
            (skill / "LICENSE").write_text("", encoding="utf-8")
            target = Path(d) / "dest/example"
            target.mkdir(parents=True)
            (target / "SKILL.md").write_text("original", encoding="utf-8")
            with mock.patch.object(install_skills, "SRC", skill.parent):
                with self.assertRaises(ValueError):
                    install_skills.install(target.parent, force=True)
            self.assertEqual((target / "SKILL.md").read_text(encoding="utf-8"), "original")

    def test_missing_fallback_license_does_not_replace_existing_skill(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "source"
            skill = source / "example"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("new", encoding="utf-8")
            target = Path(d) / "dest/example"
            target.mkdir(parents=True)
            (target / "SKILL.md").write_text("original", encoding="utf-8")
            with mock.patch.object(install_skills, "SRC", source), \
                    mock.patch.object(install_skills, "LICENSE", Path(d) / "missing"):
                with self.assertRaises(FileNotFoundError):
                    install_skills.install(target.parent, force=True)
            self.assertEqual((target / "SKILL.md").read_text(encoding="utf-8"), "original")

    def test_skill_specific_license_is_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "source"
            skill = source / "example"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("example", encoding="utf-8")
            (skill / "LICENSE").write_text("specific license", encoding="utf-8")
            with mock.patch.object(install_skills, "SRC", source):
                install_skills.install(Path(d) / "dest")
            self.assertEqual((Path(d) / "dest/example/LICENSE").read_text(encoding="utf-8"), "specific license")

    def test_each_target_installs_all_skills(self):
        expected = len(skills())
        for target in ("claude", "codex", "grok"):
            with tempfile.TemporaryDirectory() as d:
                dest = Path(d) / target
                done, skipped = install_skills.install(dest)
                self.assertEqual(len(done), expected, target)
                self.assertEqual(skipped, [], target)
                for skill in skills():
                    self.assertTrue((dest / skill.name / "SKILL.md").is_file(), skill.name)
                    self.assertEqual((dest / skill.name / "LICENSE").read_bytes(),
                                     (skill / "LICENSE" if (skill / "LICENSE").exists() else ROOT / "LICENSE").read_bytes())

    def test_reinstall_skips_and_force_replaces(self):
        expected = len(skills())
        with tempfile.TemporaryDirectory() as d:
            install_skills.install(d)
            again, skipped = install_skills.install(d)
            self.assertEqual(again, [])
            self.assertEqual(len(skipped), expected)
            forced, _ = install_skills.install(d, force=True)
            self.assertEqual(len(forced), expected)


class Manifests(unittest.TestCase):
    def test_plugin_contains_repository_license(self):
        self.assertEqual((ROOT / "plugins/myway/LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes())

    def test_versions_are_synchronized(self):
        self.assertRegex(VERSION, r"^\d+\.\d+\.\d+$")
        files = {
            "marketplace": ROOT / ".claude-plugin/marketplace.json",
            "claude-plugin": ROOT / "plugins/myway/.claude-plugin/plugin.json",
            "codex-plugin": ROOT / "plugins/myway/.codex-plugin/plugin.json",
            "portable": ROOT / "plugins/myway/plugin.json",
            "grok": ROOT / ".grok-plugin/marketplace.json",
        }
        for label, path in files.items():
            data = json.loads(path.read_text(encoding="utf-8"))
            if label == "marketplace":
                got = data["metadata"]["version"]
                self.assertEqual(data["plugins"][0]["version"], VERSION)
            elif label == "grok":
                got = data["plugins"][0]["version"]
            else:
                got = data["version"]
            self.assertEqual(got, VERSION, label)

    def test_changelog_top_entry_is_the_current_version(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        entries = re.findall(r"(?m)^## (\d+\.\d+\.\d+) \((\d{4}-\d{2}-\d{2})\)$", text)
        self.assertTrue(entries, "CHANGELOG.md에 버전 제목이 없다")
        self.assertEqual(entries[0][0], VERSION)
        versions = [tuple(int(part) for part in version.split(".")) for version, _ in entries]
        self.assertEqual(versions, sorted(versions, reverse=True))
        self.assertEqual(len(versions), len(set(versions)))

    def test_dated_records_live_in_the_archive(self):
        dated = re.compile(r"-2026-\d\d-\d\d\.md$")
        self.assertEqual([path.name for path in (ROOT / "docs").glob("*.md") if dated.search(path.name)], [])
        self.assertGreaterEqual(len(list((ROOT / "docs/archive").glob("*.md"))), 17)

    def test_codex_submission_limits(self):
        codex = json.loads((ROOT / "plugins/myway/.codex-plugin/plugin.json").read_text(encoding="utf-8"))
        interface = codex["interface"]
        self.assertLessEqual(len(interface["displayName"]), 30)
        self.assertLessEqual(len(interface["shortDescription"]), 30)
        self.assertLessEqual(len(interface["longDescription"]), 4000)
        self.assertLessEqual(len(interface["defaultPrompt"]), 3)
        for prompt in interface["defaultPrompt"]:
            self.assertLessEqual(len(prompt), 128)
        portable = json.loads((ROOT / "plugins/myway/plugin.json").read_text(encoding="utf-8"))
        openai = portable["extensions"]["com.openai"]["interface"]
        self.assertLessEqual(len(openai["shortDescription"]), 30)
        self.assertLessEqual(len(openai["displayName"]), 30)
        # 두 매니페스트가 같은 항목을 따로 적는다. 한쪽만 고치면 설치 화면의 설명이 호스트마다 달라진다.
        for key in sorted(set(interface) & set(openai)):
            self.assertEqual(openai[key], interface[key], key)

    def test_marketplace_entries_resolve(self):
        market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        for entry in market["plugins"]:
            source = entry["source"]
            self.assertTrue(source.startswith("./"))
            self.assertTrue((ROOT / source[2:]).is_dir(), source)
        codex = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text(encoding="utf-8"))
        for entry in codex["plugins"]:
            self.assertEqual(entry["policy"]["installation"], "AVAILABLE")
            self.assertEqual(entry["policy"]["authentication"], "ON_INSTALL")
            self.assertTrue((ROOT / entry["source"]["path"][2:]).is_dir())
        grok = json.loads((ROOT / ".grok-plugin/marketplace.json").read_text(encoding="utf-8"))
        for entry in grok["plugins"]:
            self.assertEqual(entry["source"]["type"], "local")
            self.assertTrue((ROOT / entry["source"]["path"][2:]).is_dir())


class OfficeCalculationStatus(unittest.TestCase):
    def test_calculation_values_have_four_state_semantics(self):
        self.assertEqual(check_office.classify_calculation_value(30, 30)["status"], "PASS")
        self.assertEqual(check_office.classify_calculation_value(31, 30)["status"], "FAIL")
        self.assertEqual(check_office.classify_calculation_value("#REF!", 30)["status"], "FAIL")
        self.assertEqual(check_office.classify_calculation_value(None, 30)["status"], "NOT VERIFIED")

    def test_xlsx_recalculation_without_engine_is_not_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "sample.xlsx"
            source.write_bytes(b"fixture")
            with mock.patch.object(check_office.shutil, "which", return_value=None):
                result = check_office.recalculate_xlsx(source, "=SUM(B2:B3)", 30)
        self.assertEqual(result["status"], "NOT VERIFIED")
        self.assertIn("unavailable", result["reason"])

    def test_office_check_exit_does_not_claim_calculation_pass(self):
        args = mock.Mock(out=None)
        with mock.patch("check_office.argparse.ArgumentParser.parse_args", return_value=args), \
             mock.patch.object(check_office, "check", return_value={
                 "pptx": {}, "docx": {}, "xlsx": {"calculation": {"status": "NOT VERIFIED"}},
                 "files": [],
             }), mock.patch("check_office.sys.stdout", new_callable=io.StringIO):
            self.assertEqual(check_office.main([]), 2)

        with mock.patch("check_office.argparse.ArgumentParser.parse_args", return_value=args), \
             mock.patch.object(check_office, "check", return_value={
                 "pptx": {}, "docx": {}, "xlsx": {"calculation": {"status": "PASS"}},
                 "files": [],
             }), mock.patch("check_office.sys.stdout", new_callable=io.StringIO):
            self.assertEqual(check_office.main([]), 0)

        with mock.patch("check_office.argparse.ArgumentParser.parse_args", return_value=args), \
             mock.patch.object(check_office, "check", return_value={
                 "pptx": {}, "docx": {}, "xlsx": {"calculation": {"status": "FAIL"}},
                 "files": [],
             }), mock.patch("check_office.sys.stdout", new_callable=io.StringIO):
            self.assertEqual(check_office.main([]), 1)

    def test_office_check_returns_not_verified_when_calc_engine_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(check_office.shutil, "which", return_value=None):
            result = check_office.main(["--out", tmp])
        self.assertEqual(result, 2)


class SkillAssets(unittest.TestCase):
    def test_packaged_shared_preview_copies_match(self):
        source = (SKILLS_DIR / "office-docs/references/preview-first.md").read_bytes()
        for skill in ("writing", "incident-rca"):
            self.assertEqual((SKILLS_DIR / skill / "references/preview-first.md").read_bytes(), source)

    def test_standalone_office_contract_has_no_repository_dependency(self):
        text = (SKILLS_DIR / "office-docs/references/review-contract.md").read_text(encoding="utf-8")
        self.assertNotIn("`docs/", text)

    def test_every_skill_has_openai_yaml(self):
        for skill in skills():
            meta = skill / "agents/openai.yaml"
            self.assertTrue(meta.is_file(), skill.name)
            text = meta.read_text(encoding="utf-8")
            self.assertIn("display_name:", text)
            self.assertIn("short_description:", text)

    def test_readme_lists_every_skill(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        listed = set(re.findall(r"^\| `([a-z0-9-]+)` \|", text, re.M))
        self.assertEqual(listed, {s.name for s in skills()})

    def test_claude_md_lists_all_version_files(self):
        text = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
        for rel in ("VERSION", ".claude-plugin/marketplace.json",
                    "plugins/myway/.claude-plugin/plugin.json",
                    "plugins/myway/.codex-plugin/plugin.json",
                    "plugins/myway/plugin.json", ".grok-plugin/marketplace.json", "CHANGELOG.md"):
            self.assertIn(rel, text)

    def test_docs_have_no_local_absolute_paths(self):
        docs = [ROOT / "README.md", ROOT / "README.en.md", ROOT / "CHANGELOG.md", ROOT / "SECURITY.md",
                *sorted((ROOT / "docs").rglob("*.md"))]
        self.assertGreater(len(docs), 30)
        self.assertTrue(any(path.parent.name == "archive" for path in docs))
        # 이전 패턴은 역슬래시 두 개를 요구해서 `C:\dir` 같은 보통의 경로를 잡지 못했다.
        pattern = re.compile(r"\b[A-Za-z]:\\[A-Za-z]")
        self.assertIsNotNone(pattern.search("예: D:" + "\\work\\notes"))
        for path in docs:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(pattern.search(text), path.name)
            self.assertIsNone(re.search(r"/home/[a-z][\w.-]*/", text), path.name)

    def test_gitattributes_forces_lf(self):
        text = (ROOT / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("eol=lf", text)


class DocumentLinks(unittest.TestCase):
    def test_readme_relative_links_exist(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)\s#]+)\)", text):
            if target.startswith(("http://", "https://", "#")):
                continue
            self.assertTrue((ROOT / target).exists(), target)

    def test_platform_docs_reference_files_exist(self):
        text = (ROOT / "docs/PLATFORMS.md").read_text(encoding="utf-8")
        for rel in (".claude-plugin/marketplace.json",
                    ".agents/plugins/marketplace.json",
                    ".grok-plugin/marketplace.json"):
            self.assertIn(rel, text)
            self.assertTrue((ROOT / rel).is_file(), rel)


if __name__ == "__main__":
    unittest.main()
