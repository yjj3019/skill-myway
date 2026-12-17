import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import validate_repo  # noqa: E402


VER = (ROOT / "VERSION").read_text(encoding="utf-8").strip()


class ValidateRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        ignored = {".git", "__pycache__", "tests", "eval-results*", "node_modules", ".manual-eval", ".myway-tmp"}
        # A project-local temporary directory must not copy itself recursively.
        for local in (Path(tempfile.gettempdir()), Path(sys.prefix)):
            try:
                ignored.add(local.resolve().relative_to(ROOT.resolve()).parts[0])
            except (ValueError, IndexError):
                pass
        shutil.copytree(ROOT, self.tmp / "r", ignore=shutil.ignore_patterns(*ignored))
        self.r = self.tmp / "r"
        shutil.copytree(ROOT / "tests/eval_cases", self.r / "tests/eval_cases")
        shutil.copy2(ROOT / "tests/eval_inputs.sha256.json", self.r / "tests")

    def errs(self, terms=()):
        return validate_repo.validate(self.r, terms)

    def skill(self, name="writing"):
        return self.r / "plugins/myway/skills" / name / "SKILL.md"

    def test_clean_repo_passes(self):
        self.assertEqual(self.errs(), [])

    def test_eval_baseline_tracks_changed_added_and_missing_text(self):
        corpus = self.r / "tests/eval_cases"
        changed = corpus / "cases.json"
        changed.write_bytes(changed.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.assertEqual(self.errs(), [])
        changed.write_bytes(changed.read_bytes() + b" ")
        (corpus / "new.md").write_text("additional rubric", encoding="utf-8")
        (corpus / "review-rubric.json").unlink()
        mismatches = {err.split(": ")[-1] for err in self.errs() if "평가 입력 기준 불일치" in err}
        self.assertEqual(mismatches, {"cases.json", "new.md", "review-rubric.json"})

    def test_malformed_manifest_shapes_return_diagnostics(self):
        for relative, transform in (
            (".claude-plugin/marketplace.json", lambda m: []),
            (".agents/plugins/marketplace.json", lambda m: None),
            (".grok-plugin/marketplace.json", lambda m: "grok"),
            ("plugins/myway/plugin.json", lambda m: [1]),
            (".claude-plugin/marketplace.json", lambda m: dict(m, metadata=[])),
            (".claude-plugin/marketplace.json", lambda m: dict(m, metadata={})),
            (".agents/plugins/marketplace.json", lambda m: dict(m, plugins=[dict(m["plugins"][0], source="./docs")])),
            (".grok-plugin/marketplace.json", lambda m: dict(m, plugins=[
                dict(m["plugins"][0], source={"type": "local", "path": "./docs"})])),
            (".claude-plugin/marketplace.json", lambda m: dict(m, plugins=[None])),
            (".agents/plugins/marketplace.json", lambda m: dict(m, plugins=m["plugins"] * 2)),
            (".agents/plugins/marketplace.json", lambda m: dict(m, plugins=[dict(m["plugins"][0], policy="on")])),
            (".grok-plugin/marketplace.json", lambda m: dict(m, plugins=[dict(m["plugins"][0], source="local")])),
        ):
            path = self.r / relative
            original = path.read_bytes()
            with self.subTest(relative=relative):
                path.write_text(json.dumps(transform(json.loads(original))), encoding="utf-8")
                errors = []
                validate_repo.check_manifests(self.r, errors)
                self.assertTrue(errors)
            path.write_bytes(original)

    def test_escaped_duplicate_manifest_version_is_rejected(self):
        path = self.r / "plugins/myway/plugin.json"
        raw = path.read_text(encoding="utf-8")
        path.write_text(raw.replace('"version":', r'"versi\u006fn":"wrong","version":'), encoding="utf-8")
        self.assertTrue(any("duplicate JSON key" in err for err in self.errs()))

    def test_generated_directory_is_skipped_only_if_git_proves_untracked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".git").mkdir()
            (root / ".manual-eval").mkdir()
            (root / ".test-tmp").mkdir()
            (root / ".manual-eval" / "tracked.txt").write_text("x", encoding="utf-8")
            (root / ".test-tmp" / "generated.txt").write_text("x", encoding="utf-8")
            with mock.patch.object(validate_repo.subprocess, "run", return_value=mock.Mock(stdout=b".manual-eval/tracked.txt\0")):
                files = {p.relative_to(root).as_posix() for p in validate_repo.iter_workspace_files(root)}
            self.assertIn(".manual-eval/tracked.txt", files)
            self.assertNotIn(".test-tmp/generated.txt", files)

    def test_without_git_evidence_generated_directory_is_not_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".manual-eval").mkdir()
            (root / ".manual-eval" / "file.txt").write_text("x", encoding="utf-8")
            self.assertIn(root / ".manual-eval" / "file.txt", list(validate_repo.iter_workspace_files(root)))

    def test_missing_plugin_license_fails(self):
        (self.r / "plugins/myway/LICENSE").unlink()
        self.assertTrue(any("LICENSE" in error for error in self.errs()))

    def test_changed_plugin_license_fails(self):
        (self.r / "plugins/myway/LICENSE").write_text("incomplete", encoding="utf-8")
        self.assertTrue(any("LICENSE" in error for error in self.errs()))

    def test_manifest_license_that_differs_from_root_license_fails(self):
        # 결정 문서는 한때 MIT라고 적고 배포물은 Apache-2.0이었다. 표기가 갈리면 검사가 잡아야 한다.
        for relative in validate_repo.MANIFEST_FILES:
            path = self.r / "plugins/myway" / relative
            original = path.read_bytes()
            data = json.loads(original)
            self.assertEqual(data["license"], "Apache-2.0", relative)
            data["license"] = "MIT"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.subTest(relative=relative):
                self.assertTrue(any("루트 LICENSE(Apache-2.0)와 다름" in error for error in self.errs()))
            path.write_bytes(original)
        self.assertEqual(self.errs(), [])

    def test_readme_that_does_not_name_the_root_license_fails(self):
        for name in ("README.md", "README.en.md"):
            path = self.r / name
            original = path.read_text(encoding="utf-8")
            self.assertTrue(validate_repo.LICENSE_MENTIONS["Apache-2.0"].search(original), name)
            path.write_text(validate_repo.LICENSE_MENTIONS["Apache-2.0"].sub("MIT License", original), encoding="utf-8")
            with self.subTest(name=name):
                self.assertTrue(any(error.startswith(f"{name}: 루트 LICENSE") for error in self.errs()))
            path.write_text(original, encoding="utf-8")

    def test_license_mention_patterns_accept_common_spellings_only(self):
        apache = validate_repo.LICENSE_MENTIONS["Apache-2.0"]
        for text in ("Apache License 2.0", "Apache-2.0", "Apache License, Version 2.0", "apache 2.0"):
            self.assertTrue(apache.search(text), text)
        for text in ("Apache HTTP Server", "Apache License 1.1", "MIT License"):
            self.assertFalse(apache.search(text), text)
        self.assertFalse(validate_repo.LICENSE_MENTIONS["MIT"].search("SUBMIT or LIMITS"))

    def test_name_mismatch(self):
        p = self.skill()
        p.write_text(p.read_text(encoding="utf-8").replace("name: writing", "name: other", 1), encoding="utf-8")
        self.assertTrue(any("name" in e for e in self.errs()))

    def test_long_description(self):
        p = self.skill()
        t = p.read_text(encoding="utf-8").splitlines()
        i = next(n for n, l in enumerate(t) if l.startswith("description:"))
        t[i] = "description: " + "가" * 1100
        p.write_text("\n".join(t) + "\n", encoding="utf-8")
        self.assertTrue(any("description" in e for e in self.errs()))

    def test_yaml_unsafe_description(self):
        p = self.skill()
        t = p.read_text(encoding="utf-8").splitlines()
        i = next(n for n, l in enumerate(t) if l.startswith("description:"))
        t[i] = "description: 사용법: 이렇게 쓴다"
        p.write_text("\n".join(t) + "\n", encoding="utf-8")
        self.assertTrue(any("YAML" in e for e in self.errs()))

    def test_crlf_frontmatter_ok(self):
        p = self.skill()
        p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(self.errs(), [])

    def test_bom_frontmatter_ok(self):
        p = self.skill()
        p.write_bytes(b"\xef\xbb\xbf" + p.read_bytes())
        self.assertEqual(self.errs(), [])

    def test_source_path_traversal_rejected(self):
        mp = self.r / ".claude-plugin/marketplace.json"
        data = json.loads(mp.read_text(encoding="utf-8"))
        data["plugins"][0]["source"] = "./plugins/../../outside"
        mp.write_text(json.dumps(data), encoding="utf-8")
        self.assertTrue(any("'..'" in e for e in self.errs()))

    def test_validation_is_repeatable(self):
        self.assertEqual(self.errs(), self.errs())

    def test_version_mismatch(self):
        (self.r / "VERSION").write_text("9.9.9\n")
        self.assertTrue(any("버전" in e for e in self.errs()))

    def test_root_plugin_version_mismatch(self):
        p = self.r / "plugins/myway/plugin.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        data["version"] = "0.0.1"
        p.write_text(json.dumps(data), encoding="utf-8")
        self.assertTrue(any("plugin.json" in e for e in self.errs()))

    def test_missing_root_plugin(self):
        (self.r / "plugins/myway/plugin.json").unlink()
        self.assertTrue(any("plugin.json 없음" in e for e in self.errs()))

    def test_codex_version_mismatch(self):
        p = self.r / "plugins/myway/.codex-plugin/plugin.json"
        p.write_text(p.read_text(encoding="utf-8").replace(VER, "0.0.1"), encoding="utf-8")
        self.assertTrue(any("codex" in e for e in self.errs()))

    def test_codex_plugin_manifest_missing(self):
        (self.r / "plugins/myway/.codex-plugin/plugin.json").unlink()
        self.assertTrue(any("codex" in e.lower() for e in self.errs()))

    def test_codex_plugin_skills_path_invalid(self):
        p = self.r / "plugins/myway/.codex-plugin/plugin.json"
        meta = json.loads(p.read_text(encoding="utf-8"))
        for skills in (None, "", [], "./missing", "../skills", ".claude-plugin"):
            with self.subTest(skills=skills):
                meta["skills"] = skills
                p.write_text(json.dumps(meta), encoding="utf-8")
                self.assertTrue(any("skills" in e for e in self.errs()))

    def test_codex_marketplace_bad_path(self):
        p = self.r / ".agents/plugins/marketplace.json"
        p.write_text(p.read_text(encoding="utf-8").replace("./plugins/myway", "./nope"), encoding="utf-8")
        self.assertTrue(any("Codex" in e for e in self.errs()))

    def test_codex_marketplace_missing(self):
        (self.r / ".agents/plugins/marketplace.json").unlink()
        self.assertTrue(any("Codex" in e for e in self.errs()))

    def test_grok_marketplace_version_and_path(self):
        p = self.r / ".grok-plugin/marketplace.json"
        raw = p.read_text(encoding="utf-8")
        p.write_text(raw.replace(VER, "0.0.1"), encoding="utf-8")
        self.assertTrue(any("grok" in e for e in self.errs()))
        p.write_text(raw.replace("./plugins/myway", "./nope"), encoding="utf-8")
        self.assertTrue(any("Grok" in e for e in self.errs()))

    def test_broken_manifest(self):
        (self.r / ".claude-plugin/marketplace.json").write_text("{")
        self.assertTrue(self.errs())

    def test_missing_reference(self):
        p = self.skill()
        p.write_text(p.read_text(encoding="utf-8") + "\n`references/nope-missing.md`\n", encoding="utf-8")
        self.assertTrue(any("nope-missing" in e for e in self.errs()))

    def test_frontmatter_key_allowlist(self):
        p = self.skill()
        p.write_text(p.read_text(encoding="utf-8").replace("name: writing\n", "name: writing\ncustom: x\n", 1),
                     encoding="utf-8")
        self.assertTrue(any("frontmatter 키" in e for e in self.errs()))

    def test_description_requires_positive_trigger(self):
        p = self.skill()
        t = p.read_text(encoding="utf-8").splitlines()
        i = next(n for n, l in enumerate(t) if l.startswith("description:"))
        t[i] = "description: 이것은 설명입니다"
        p.write_text("\n".join(t) + "\n", encoding="utf-8")
        self.assertTrue(any("긍정 트리거" in e for e in self.errs()))

    def test_heading_slug_handles_korean_and_duplicates(self):
        slugs = validate_repo.heading_slugs("# 입력 확인!\n\n# 입력 확인?\n\n## 안내 (2차)\n")
        self.assertEqual(slugs, {"입력-확인", "입력-확인-1", "안내-2차"})

    def test_anchor_links_must_match_reference_headings(self):
        ref = self.r / "plugins/myway/skills/writing/references/test-anchors.md"
        ref.write_text("# 제목 입력 확인\n\n## 2단계: 검토 (Revision)\n", encoding="utf-8")
        p = self.skill()
        p.write_text(p.read_text(encoding="utf-8") +
                     "\n[올바른 앵커](references/test-anchors.md#제목-입력-확인)\n"
                     "[틀린 앵커](references/test-anchors.md#없는-제목)\n", encoding="utf-8")
        errors = self.errs()
        self.assertTrue(any("없는-제목" in e for e in errors))
        self.assertFalse(any("제목-입력-확인" in e for e in errors))

    def test_anchor_links_work_when_skill_path_is_not_normalized(self):
        # 링크·8.3 단축 이름 대신 `..`를 낀 경로로 resolve 불일치를 재현한다(플랫폼 무관).
        skill = self.skill().parent
        (skill / "references").mkdir(exist_ok=True)
        (skill / "references/test-anchors.md").write_text("# 제목 입력 확인\n", encoding="utf-8")
        self.skill().write_text(self.skill().read_text(encoding="utf-8") +
                                "\n[앵커](references/test-anchors.md#제목-입력-확인)\n", encoding="utf-8")
        errors = []
        validate_repo.check_skill_markdown_links(skill.parent / skill.name / ".." / skill.name, errors)
        self.assertEqual(errors, [])

    def test_anchor_link_target_must_exist(self):
        p = self.skill()
        p.write_text(p.read_text(encoding="utf-8") + "\n[없는 대상](references/nope.md#아무거나)\n", encoding="utf-8")
        self.assertTrue(any("대상 파일 없음" in e for e in self.errs()))

    def test_anchor_links_inside_code_fences_are_ignored(self):
        ref = self.r / "plugins/myway/skills/writing/references/test-anchors.md"
        ref.write_text("# 펜스-안-제목", encoding="utf-8")
        p = self.skill()
        p.write_text(p.read_text(encoding="utf-8") +
                     "\n```\n[링크](references/test-anchors.md#틀린-앵커)\n```\n", encoding="utf-8")
        self.assertEqual(self.errs(), [])

    def test_skill_must_not_depend_on_files_outside_its_folder(self):
        ref = self.r / "plugins/myway/skills/writing/references/test-outside.md"
        for bad in ("`docs/SKILL-AUTHORING.md`를 따른다.", "`scripts/run_tests.py`를 실행한다.", "[옆](../../devlog/SKILL.md)"):
            ref.write_text(bad + "\n", encoding="utf-8")
            self.assertTrue(any("test-outside.md" in e for e in self.errs()), bad)
        for fine in ("skill-myway 저장소에서는 `docs/SKILL-AUTHORING.md`를 따른다.", "[본문](../SKILL.md)", "사용자 프로젝트의 `docs/plan.md`"):
            ref.write_text(fine + "\n", encoding="utf-8")
            self.assertEqual(self.errs(), [], fine)

    def test_long_reference_needs_contents_near_the_top(self):
        ref = self.r / "plugins/myway/skills/writing/references/test-long.md"
        body = "본문\n" * 101
        ref.write_text("# 제목\n\n" + body + "## 목차\n", encoding="utf-8")
        self.assertTrue(any("목차" in e for e in self.errs()))
        ref.write_text("# 제목\n\n## 목차\n\n" + body, encoding="utf-8")
        self.assertEqual(self.errs(), [])

    def test_sensitive_patterns(self):
        n = self.r / "docs" / "x.md"
        for bad in ("a" * 32, "me@" + "corp.test", "10.1." + "2.3", "/home" + "/someone/x", "ghp_" + "a" * 20, "CVE-" + "2026-12345", "RHSA-" + "2026:1234"):
            n.write_text(bad)
            self.assertTrue(any("민감" in e for e in self.errs()), bad)

    def test_safe_values_allowed(self):
        (self.r / "docs" / "x.md").write_text("203.0.113.5 and a@example.com and 127.0.0.1")
        self.assertEqual(self.errs(), [])

    def test_banned_terms(self):
        (self.r / "docs" / "x.md").write_text("Secret Corp")
        self.assertTrue(any("금지어" in e for e in self.errs(["secret corp"])))


class RhelCveExample(unittest.TestCase):
    def setUp(self):
        self.skill_dir = ROOT / "plugins/myway/skills/rhel-cve"
        self.checker_spec = importlib.util.spec_from_file_location(
            "cve_report_check", self.skill_dir / "scripts/check_report.py")
        self.checker = importlib.util.module_from_spec(self.checker_spec)
        self.checker_spec.loader.exec_module(self.checker)
        example = (self.skill_dir / "references/report-example.md").read_text(encoding="utf-8-sig")
        self.body = example.split("\n<!-- REPORT START -->\n", 1)[1]

    def test_example_passes_checker(self):
        import subprocess
        d = self.skill_dir
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "CVE-2099-00001_리포트.md"
            f.write_text(self.body, encoding="utf-8")
            r = subprocess.run([sys.executable, str(d / "scripts/check_report.py"), str(f)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_concise_body_contract_and_batch_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "CVE-2099-00001_리포트.md"
            for old, new in (
                ("번역: 네트워크", "요약: 네트워크"),
                ("번역: 네트워크", "다른 설명\n번역: 네트워크"),
                ("**문제**", "**문제** 중복입니다.\n**문제**"),
                ("번역: 네트워크", "> 두 번째 인용\n번역: 네트워크"),
                ("**문제**", "**원인**"),
                ("| RHEL | 패키지 | 상태 | 조치 |", "| RHEL | 상태 |"),
                ("| parserx | Out of support scope | 미확인 |", "| parserx | 정상 | 조치 없음 |"),
                ("| parserx | 미확인 | 미확인 |", "| parserx | 미확인 | 임의 조치 |"),
                ("1. **RHEL 9", "* **RHEL 9"),
                (self.checker.SCOPE_NOTE, "범위 미확인"),
            ):
                with self.subTest(old=old):
                    path.write_text(self.body.replace(old, new, 1), encoding="utf-8")
                    self.assertTrue(self.checker.check(path))

    def test_report_filename_must_match_cve_in_title(self):
        with tempfile.TemporaryDirectory() as td:
            report = Path(td) / "CVE-2099-00002_리포트.md"
            report.write_text(self.body, encoding="utf-8")
            self.assertTrue(self.checker.check(report))

    def test_headings_inside_code_fences_do_not_count_as_structure(self):
        with tempfile.TemporaryDirectory() as td:
            report = Path(td) / "CVE-2099-00001_리포트.md"
            hidden = self.body.replace("### 3. 완화 방법(Mitigation)",
                                       "```\n### 3. 완화 방법(Mitigation)\n```", 1)
            report.write_text(hidden, encoding="utf-8")
            self.assertTrue(self.checker.check(report))

    def test_report_checker_rejects_structural_errors(self):
        import importlib.util
        checker = self.checker
        body = self.body
        with tempfile.TemporaryDirectory() as td:
            report = Path(td) / "CVE-2099-00001_리포트.md"
            def errors(text, name=None):
                target = Path(td) / (name or report.name)
                target.write_text(text, encoding="utf-8")
                return checker.check(target)
            self.assertEqual(errors(body), [])
            self.assertTrue(errors(body, "wrong-name.md"))
            for changed in (
                body.replace("# CVE-2099-00001 -", "# 추가 제목\\n\\n# CVE-2099-00001 -", 1),
                body.replace("### 3. 완화 방법(Mitigation)", "### 3. 기타"),
                body.replace("### 5. 결론", "##### 5. 결론"),
                body.replace("Fixed Package | RHSA", "Package | RHSA"),
                body.replace("2099-08-10 기준 )", "YYYY-MM-DD 기준 )"),
                body.replace("| RHEL 9 | 기본 | parserx | parserx-3.1.2-1.el9.x86_64 |", "| RHEL 9 | 기본 | parserx | parserx-0:3.1.2-1.el9.x86_64 |"),
            ):
                self.assertTrue(errors(changed))
            self.assertTrue(errors(body.replace("# CVE-2099-00001 -", "# CVE-2099-00001, CVE-2099-00002 -", 1),
                                   "CVE-2099-00001_리포트.md"))

    def test_integrated_checker_requires_each_cve_linked_in_eight_column_table(self):
        lines = [
            "# RHEL CVE 통합 리포트 - 접수 3건 → 고유 2건", "",
            "환경 범위: 가상 시험 자료.", "", "Environment", "-----------", "* Red Hat Enterprise Linux 9", "",
            "### CVE-2099-00001", "### 1. 취약점 개요", "보안등급", "Impact : Moderate", "CVSS v3 Base Score : 미확인", "기준일 : 2099-08-10 (가상 자료)",
            "### 2. 영향", "### 3. 완화 방법(Mitigation)", "### 4. 추가 정보", "### 5. 결론", "",
            "### CVE-2099-00002", "### 1. 취약점 개요", "보안등급", "Impact : Moderate", "CVSS v3 Base Score : 미확인", "기준일 : 2099-08-10 (가상 자료)",
            "### 2. 영향", "### 3. 완화 방법(Mitigation)", "### 4. 추가 정보", "### 5. 결론", "",
            "영향을 받는 패키지 및 발행된 레드햇 보안 공지 ( 2099-08-10 기준 )", "------------------------------------------", "",
            "| CVE ID | RHEL | Lifecycle | Components | Fixed Package | RHSA | Release Date | 비고 |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
            "| CVE-2099-00001 | RHEL 9 | 기본 | pkg-a | 미발행 (Affected) | - | - | 가상 |",
            "| CVE-2099-00002 | RHEL 9 | 기본 | pkg-b | 미발행 (Affected) | - | - | 가상 |",
            "", self.checker.SCOPE_NOTE, "", "참고문서", "----", "* 가상 자료로 외부 조회 없음"
        ]
        overview = [
            "> 가상 설명", "번역: 가상 설명", "**문제** 가상 문제입니다.",
            "**해결** 자료를 확인합니다.", "**분석 대상 제품**",
            "| RHEL | 패키지 | 상태 | 조치 |", "| --- | --- | --- | --- |",
            "| RHEL 9 | pkg-a | Affected | 미확인 |",
        ]
        expanded = []
        for line in lines:
            expanded.append(line)
            if line == "### 1. 취약점 개요":
                expanded.extend(overview)
            elif line == "### 5. 결론":
                expanded.append("1. **상태 미확인.** 자료를 확인합니다.")
        valid = "\n".join(expanded)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "RHEL_CVE_리포트_20990810.md"
            path.write_text(valid, encoding="utf-8")
            self.assertEqual(self.checker.check(path), [])
            with_html = valid.replace("가상 시험 자료.", "<strong>가상 시험 자료.</strong>", 1)
            path.write_text(with_html, encoding="utf-8")
            self.assertTrue(any("HTML" in error for error in self.checker.check(path)))
            missing_second_translation = valid.rsplit("번역: 가상 설명", 1)
            path.write_text("누락".join(missing_second_translation), encoding="utf-8")
            self.assertTrue(any("번역" in error for error in self.checker.check(path)))
            missing_second_grade = valid.rsplit("CVSS v3 Base Score : 미확인", 1)
            path.write_text("점수 누락".join(missing_second_grade), encoding="utf-8")
            self.assertTrue(any("CVSS v3 Base Score" in error for error in self.checker.check(path)))
            path.write_text(valid.replace("| CVE-2099-00002 |", "| CVE-2099-00003 |"), encoding="utf-8")
            self.assertTrue(self.checker.check(path))
            path.write_text(valid.replace("| CVE ID | RHEL | Lifecycle | Components | Fixed Package | RHSA | Release Date | 비고 |",
                                          "| RHEL | Lifecycle | Components | Fixed Package | RHSA | Release Date | 비고 |"), encoding="utf-8")
            self.assertTrue(self.checker.check(path))


class RunTests(unittest.TestCase):
    def test_zero_tests_fail(self):
        import run_tests
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run_tests.run(d), 1)

    def test_skip_fails(self):
        import run_tests
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "test_x.py").write_text(
                "import unittest\nclass T(unittest.TestCase):\n"
                "    @unittest.skip('x')\n    def test_a(self): pass\n", encoding="utf-8")
            self.assertEqual(run_tests.run(d), 1)


class InstallCodex(unittest.TestCase):
    def test_copy_and_skip(self):
        import install_skills
        expected = len([p for p in (ROOT / "plugins/myway/skills").iterdir() if (p / "SKILL.md").is_file()])
        with tempfile.TemporaryDirectory() as d:
            done, skipped = install_skills.install(d)
            self.assertEqual(len(done), expected)
            self.assertTrue((Path(d) / "writing" / "SKILL.md").is_file())
            done2, skipped2 = install_skills.install(d)
            self.assertEqual((done2, len(skipped2)), ([], expected))
            done3, _ = install_skills.install(d, force=True)
            self.assertEqual(len(done3), expected)

    def test_main_target_grok_uses_dest(self):
        import install_skills
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(install_skills.main(["--dest", d]), 0)
            self.assertTrue((Path(d) / "devlog" / "SKILL.md").is_file())

    def test_targets_include_claude(self):
        import install_skills
        self.assertEqual(install_skills.TARGETS["claude"], "~/.claude/skills")
        self.assertEqual(install_skills.TARGETS["codex"], "~/.agents/skills")
        self.assertEqual(install_skills.TARGETS["grok"], "~/.grok/skills")


class PackageSkill(unittest.TestCase):
    def build(self, out):
        import package_skill
        src = ROOT / "plugins/myway/skills/writing"
        return package_skill.build(src, Path(out), "0.0.0")

    def test_zip_contains_skill_and_references(self):
        import zipfile
        with tempfile.TemporaryDirectory() as d:
            dest, count, digest = self.build(d)
            self.assertTrue(dest.is_file())
            self.assertEqual(dest.name, "myway-writing-0.0.0.zip")
            with zipfile.ZipFile(dest) as archive:
                names = archive.namelist()
            self.assertIn("writing/SKILL.md", names)
            self.assertIn("writing/references/blog-post.md", names)
            self.assertFalse(any("__pycache__" in name for name in names))
            self.assertEqual(len(digest), 64)
            self.assertEqual(count, len(names))

    def test_output_is_reproducible(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            _, _, first = self.build(a)
            _, _, second = self.build(b)
            self.assertEqual(first, second)

    def test_unknown_skill_fails(self):
        import package_skill
        with self.assertRaises(SystemExit):
            package_skill.skill_dirs(["no-such-skill"])


class FrontmatterRules(unittest.TestCase):
    def issues(self, text):
        return validate_repo.frontmatter_issues(text)

    def test_duplicate_key_is_flagged(self):
        found = self.issues("---\nname: a\ndescription: \"x\"\nname: b\n---\n")
        self.assertTrue(any("중복 키: name x2" in item for item in found))

    def test_indented_continuation_is_multiline_value(self):
        self.assertTrue(any("여러 줄 값" in item
                           for item in self.issues("---\nname: a\ndescription: \"x\"\n  계속\n---\n")))

    def test_list_and_bool_values_are_suspected(self):
        found = self.issues("---\nname: a\nitems: [x]\nflag: true\n---\n")
        self.assertTrue(any("비문자열" in item for item in found))
        self.assertTrue(any("true" in item for item in found))

    def test_unclosed_quote_is_flagged(self):
        self.assertTrue(any("따옴표가 닫히지 않음" in item
                           for item in self.issues("---\nname: a\ndescription: \"x\n---\n")))

    def test_clean_frontmatter_has_no_issues(self):
        self.assertEqual(self.issues("---\nname: a\ndescription: \"글을 검토한다\"\n---\n"), [])

    def test_no_frontmatter_has_no_issues(self):
        self.assertEqual(self.issues("본문만 있음"), [])

    def test_check_skills_reports_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = Path(tmp) / "plugin"
            skill = plugin / "skills" / "demo"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text(
                "---\nname: demo\ndescription: \"검토한다\"\nname: demo\n---\n본문\n", encoding="utf-8")
            errors = []
            validate_repo.check_skills([plugin], errors)
            self.assertTrue(any("중복 키: name x2" in error for error in errors))

    def test_name_rule_is_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = Path(tmp) / "plugin"
            skill = plugin / "skills" / "Bad_Name"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text(
                "---\nname: Bad_Name\ndescription: \"검토한다\"\n---\n본문\n", encoding="utf-8")
            errors = []
            validate_repo.check_skills([plugin], errors)
            self.assertTrue(any("소문자·숫자·하이픈만" in error for error in errors))


class FstringCompat(unittest.TestCase):
    """3.12 이상 인터프리터에서도 3.11 이하에서 깨지는 f-string 문법을 찾는다(1.54.1 재발 방지)."""

    BACKSLASH = "x = 1\nprint(f\"{'\\n'.join([])}\")\n"
    SAME_QUOTE = "d = {}\nprint(f\"{d[\"q\"]}\")\n"
    NESTED_BACKSLASH = "print(f\"{f'a\\n'}\")\n"
    CLEAN = ["x = 1\nprint(f\"{x!r}\")\n", "x = 1\nprint(f\"a\\n{x}\")\n",
             "d = {}\nprint(f\"{d['q']}\")\n", "d = {}\nprint(f\"\"\"{d[\"q\"]}\"\"\")\n"]

    def assert_detected(self, src, kind):
        if sys.version_info < (3, 12):
            # 3.11 이하는 컴파일러가 직접 거부하므로 같은 입력이 SyntaxError여야 한다.
            with self.assertRaises(SyntaxError):
                compile(src, "<sample>", "exec")
        else:
            self.assertIn(kind, [k for _, k in validate_repo.fstring_pre312_issues(src)])

    def test_backslash_in_replacement_field_is_detected(self):
        self.assert_detected(self.BACKSLASH, "backslash")

    def test_same_quote_reuse_is_detected(self):
        self.assert_detected(self.SAME_QUOTE, "same-quote")

    def test_backslash_in_nested_fstring_is_detected(self):
        self.assert_detected(self.NESTED_BACKSLASH, "backslash")

    def test_valid_fstrings_are_not_flagged(self):
        for src in self.CLEAN:
            compile(src, "<sample>", "exec")
            self.assertEqual(validate_repo.fstring_pre312_issues(src), [], src)

    def test_check_code_reports_the_file(self):
        if sys.version_info < (3, 12):
            # 3.11 이하에서는 compile 검사가 같은 일을 한다.
            with self.assertRaises(SyntaxError):
                compile(self.BACKSLASH, "<sample>", "exec")
            return
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.py"
            bad.write_text(self.BACKSLASH, encoding="utf-8")
            errors = []
            validate_repo.check_code(Path(tmp), errors, root_skips=set())
            self.assertTrue(any("bad.py" in e and "3.11" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()
