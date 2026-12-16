"""개발용·미노출 평가 세트 분리 도구(계획 M-1) 시험. 합성 파일만 쓰고 모델을 호출하지 않는다."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import holdout_check  # noqa: E402


def write_cases(directory, name, cases):
    path = Path(directory) / name
    path.write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")
    return path


def case(case_id, request):
    return {"id": case_id, "skill": "writing", "request": request, "required": ["x"], "forbidden": [], "max_chars": 100}


def split_for(directory, names, files=None, status=None):
    files = files or []
    return {"schema_version": 1, "development": list(names), "not_cases": [],
            "holdout": {"storage": "s", "path_env": "E",
                        "status": status or ("SEALED" if files else "NOT AUTHORED"), "files": files}}


class RepositorySplit(unittest.TestCase):
    def test_repository_declaration_is_consistent(self):
        self.assertEqual(holdout_check.check_split(holdout_check.load_split()), [])

    def test_every_case_file_in_the_repository_is_declared(self):
        split = holdout_check.load_split()
        declared = set(split["development"]) | set(split["not_cases"])
        present = {path.name for path in holdout_check.CASES_DIR.iterdir() if path.is_file()}
        self.assertEqual(present, declared)

    def test_declared_hold_out_is_sealed_with_hash_only(self):
        # 이 상태를 바꾸는 사람은 이 시험과 docs/VERIFICATION.md를 함께 고친다.
        split = holdout_check.load_split()
        self.assertEqual(split["holdout"]["status"], "SEALED")
        self.assertEqual([(f["name"], f["cases"]) for f in split["holdout"]["files"]], [("holdout-cases-01.json", 8)])
        # 저장소에는 이름·해시·건수만 있고 사례 본문은 없다
        self.assertFalse((holdout_check.CASES_DIR / "holdout-cases-01.json").exists())
        self.assertEqual(holdout_check.check_split(split), [])


class StrictSplit(unittest.TestCase):
    def split(self, **entry):
        data = holdout_check.load_split()
        data["holdout"]["status"] = "SEALED"
        data["holdout"]["files"] = [{"name": "sealed.json", "sha256": "a" * 64, "cases": 1, **entry}]
        return data

    def test_duplicate_key_in_the_split_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "split.json"
            path.write_text('{"holdout": 1, "holdout": 2}', encoding="utf-8")
            with self.assertRaises(ValueError):
                holdout_check.load_split(path)

    def test_bad_hash_name_and_version_type_are_reported(self):
        self.assertEqual(holdout_check.check_split(self.split()), [])
        for entry in ({"sha256": "z" * 64}, {"name": "../x.json"}):
            self.assertTrue(holdout_check.check_split(self.split(**entry)), entry)
        data = self.split()
        data["schema_version"] = True
        self.assertTrue(holdout_check.check_split(data))


class Synthetic(unittest.TestCase):
    def test_undeclared_case_file_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_cases(tmp, "a.json", [case("a-1", "요청")])
            write_cases(tmp, "b.json", [case("b-1", "요청2")])
            errors = holdout_check.check_split(split_for(tmp, ["a.json"]), tmp)
        self.assertEqual(len(errors), 1)
        self.assertIn("b.json", errors[0])

    def test_declared_file_that_is_missing_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_cases(tmp, "a.json", [case("a-1", "요청")])
            errors = holdout_check.check_split(split_for(tmp, ["a.json", "gone.json"]), tmp)
        self.assertTrue(any("gone.json" in error for error in errors))

    def test_status_must_match_the_declared_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_cases(tmp, "a.json", [case("a-1", "요청")])
            entry = {"name": "h.json", "sha256": "0" * 64, "cases": 1}
            self.assertTrue(holdout_check.check_split(split_for(tmp, ["a.json"], [entry], "NOT AUTHORED"), tmp))
            self.assertTrue(holdout_check.check_split(split_for(tmp, ["a.json"], [], "SEALED"), tmp))
            self.assertEqual(holdout_check.check_split(split_for(tmp, ["a.json"], [entry]), tmp), [])

    def test_hold_out_name_inside_the_repository_folder_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_cases(tmp, "a.json", [case("a-1", "요청")])
            entry = {"name": "a.json", "sha256": "0" * 64, "cases": 1}
            errors = holdout_check.check_split(split_for(tmp, ["a.json"], [entry]), tmp)
        self.assertTrue(any("저장소 사례 폴더" in error for error in errors))

    def test_malformed_declaration_is_rejected(self):
        self.assertTrue(holdout_check.check_split({"schema_version": 1}))
        self.assertTrue(holdout_check.check_split([]))

    def test_verify_dir_accepts_the_sealed_files_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as repo, tempfile.TemporaryDirectory() as secret:
            write_cases(repo, "dev.json", [case("dev-1", "개발 요청")])
            write_cases(secret, "h.json", [case("h-1", "숨은 요청")])
            entries = holdout_check.seal(secret)
            self.assertEqual(entries[0]["cases"], 1)
            self.assertEqual(len(entries[0]["sha256"]), 64)
            split = split_for(repo, ["dev.json"], entries)
            self.assertEqual(holdout_check.verify_dir(secret, split, repo), [])
            write_cases(secret, "extra.json", [case("e-1", "다른 요청")])
            self.assertTrue(any("extra.json" in e for e in holdout_check.verify_dir(secret, split, repo)))

    def test_changed_hold_out_file_is_detected(self):
        with tempfile.TemporaryDirectory() as repo, tempfile.TemporaryDirectory() as secret:
            write_cases(repo, "dev.json", [case("dev-1", "개발 요청")])
            write_cases(secret, "h.json", [case("h-1", "숨은 요청")])
            split = split_for(repo, ["dev.json"], holdout_check.seal(secret))
            write_cases(secret, "h.json", [case("h-1", "바뀐 요청")])
            errors = holdout_check.verify_dir(secret, split, repo)
        self.assertTrue(any("해시" in error for error in errors))

    def test_leak_by_id_or_by_request_text_is_detected(self):
        with tempfile.TemporaryDirectory() as repo, tempfile.TemporaryDirectory() as secret:
            write_cases(secret, "h.json", [case("h-1", "숨은 요청"), case("h-2", "또 다른 숨은 요청")])
            write_cases(repo, "by_id.json", [case("h-1", "다른 문장")])
            write_cases(repo, "by_text.json", [case("dev-9", "또 다른 숨은 요청")])
            write_cases(repo, "clean.json", [case("dev-1", "무관한 요청")])
            found = holdout_check.leaked(secret, repo)
        self.assertEqual(sorted(found), [("by_id.json", "h-1"), ("by_text.json", "dev-9")])

    def test_hold_out_folder_inside_the_repository_is_rejected(self):
        # 저장소 안의 폴더(.myway-tmp 등)에 둔 미노출 파일은 미노출이 아니다.
        inside = holdout_check.ROOT / ".myway-tmp" / "holdout-check-test"
        inside.mkdir(parents=True, exist_ok=True)
        try:
            write_cases(inside, "h.json", [case("h-1", "숨은 요청")])
            with tempfile.TemporaryDirectory() as repo:
                split = split_for(repo, [], holdout_check.seal(inside))
                errors = holdout_check.verify_dir(inside, split, repo)
        finally:
            for path in inside.glob("*"):
                path.unlink()
            inside.rmdir()
        self.assertTrue(any("저장소 안" in error for error in errors))

    def test_nothing_to_verify_is_reported_as_not_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            errors = holdout_check.verify_dir(tmp, split_for(tmp, []), tmp)
        self.assertEqual(len(errors), 1)
        self.assertIn("NOT AUTHORED", errors[0])

    def test_seal_prints_names_and_hashes_but_never_request_text(self):
        with tempfile.TemporaryDirectory() as secret:
            write_cases(secret, "h.json", [case("h-1", "비밀스러운 요청문")])
            self.assertNotIn("비밀스러운", json.dumps(holdout_check.seal(secret), ensure_ascii=False))

    def test_main_passes_on_the_repository(self):
        self.assertEqual(holdout_check.main([]), 0)


if __name__ == "__main__":
    unittest.main()
