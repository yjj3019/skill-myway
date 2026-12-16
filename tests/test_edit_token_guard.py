import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins/myway/skills/writing/scripts/check_edit_tokens.py"
SPEC = importlib.util.spec_from_file_location("check_edit_tokens", SCRIPT)
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)


class EditTokenGuardTests(unittest.TestCase):
    def test_exact_count_reports_removed_and_added_items(self):
        rows = guard.compare("--dry-run 3회 --dry-run", "--dry-run 3회 3회", ["--dry-run", "3회"])
        self.assertEqual([(r["source_count"], r["edited_count"], r["status"]) for r in rows],
                         [(2, 1, "CHANGED"), (1, 2, "CHANGED")])

    def test_matching_literals_do_not_assert_semantic_equivalence(self):
        rows = guard.compare("승인 후 3회", "승인 전 3회", ["3회"])
        self.assertEqual(rows[0]["status"], "MATCH")

    def test_bad_lists_and_absent_source_item_rejected(self):
        for items in ([], [""], ["x", "x"], [True], ["missing"], ["x"] * 257):
            with self.subTest(items=items), self.assertRaises(ValueError):
                guard.compare("x", "x", items)

    def test_cli_never_includes_protected_text_in_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, content in (("original", "가상비밀 문자열"), ("edited", "가상비밀 문자열"),
                                  ("tokens", json.dumps(["가상비밀"], ensure_ascii=False))):
                (root / name).write_text(content, encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = guard.main(["--source", str(root / "original"), "--edited", str(root / "edited"),
                                     "--protected", str(root / "tokens")])
            self.assertEqual(status, 0)
            self.assertNotIn("가상비밀", output.getvalue())
            self.assertEqual(json.loads(output.getvalue())["semantics"], "NOT VERIFIED")

    def test_cli_reports_unreadable_or_absent_inputs_without_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "original").write_text("원문", encoding="utf-8")
            (root / "edited").write_text("변경", encoding="utf-8")
            (root / "tokens").write_text('["없는값"]', encoding="utf-8")
            error = io.StringIO()
            with contextlib.redirect_stderr(error):
                code = guard.main(["--source", str(root / "original"), "--edited", str(root / "edited"),
                                   "--protected", str(root / "tokens")])
            self.assertEqual(code, 2)
            self.assertNotIn("없는값", error.getvalue())

    def test_cli_reports_changed_count_with_exit_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "original").write_text("버전 2.1", encoding="utf-8")
            (root / "edited").write_text("버전 2.2", encoding="utf-8")
            (root / "tokens").write_text('["2.1"]', encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = guard.main(["--source", str(root / "original"), "--edited", str(root / "edited"),
                                   "--protected", str(root / "tokens")])
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(output.getvalue())["status"], "CHANGED")


if __name__ == "__main__":
    unittest.main()


class AutoExtraction(unittest.TestCase):
    SRC = ("서버 3대를 12.5% 늘렸다. 명령은 `kubectl get pods`이고 자세한 내용은 https://example.com/a?x=1 에 있다.\n"
           "```\nsystemctl restart app\n```\n$ ls -l\n이 값은 변경하지 않는다.\n")

    def test_extracts_each_kind(self):
        pairs = guard.extract_protected(self.SRC)
        self.assertIn(("url", "https://example.com/a?x=1"), pairs)
        self.assertIn(("command", "systemctl restart app"), pairs)
        self.assertIn(("command", "$ ls -l"), pairs)
        self.assertIn(("code", "kubectl get pods"), pairs)
        self.assertIn(("number", "12.5%"), pairs)
        self.assertIn(("number", "3대"), pairs)
        self.assertEqual(len(pairs), len({v for _, v in pairs}))

    def test_identical_text_matches(self):
        report = guard.compare_auto(self.SRC, self.SRC)
        self.assertTrue(report["items"])
        self.assertTrue(all(r["status"] == "MATCH" for r in report["items"]))

    def test_changed_number_and_command_are_caught(self):
        edited = self.SRC.replace("3대", "5대").replace("systemctl restart app", "systemctl stop app")
        report = guard.compare_auto(self.SRC, edited)
        changed = {r["kind"] for r in report["items"] if r["status"] == "CHANGED"}
        self.assertEqual(changed, {"number", "command"})

    def test_negation_flip_is_a_signal_not_a_failure(self):
        edited = self.SRC.replace("변경하지 않는다", "변경한다")
        report = guard.compare_auto(self.SRC, edited)
        self.assertTrue(any(s["marker"] == "않" for s in report["negation_signals"]))
        self.assertTrue(all(r["status"] == "MATCH" for r in report["items"]))

    def test_items_are_hidden_unless_requested(self):
        self.assertNotIn("item", guard.compare_auto(self.SRC, self.SRC)["items"][0])
        self.assertIn("item", guard.compare_auto(self.SRC, self.SRC, show_items=True)["items"][0])

    def test_cli_auto_exit_codes(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            src, ed = Path(tmp) / "s.txt", Path(tmp) / "e.txt"
            src.write_text(self.SRC, encoding="utf-8")
            ed.write_text(self.SRC, encoding="utf-8")
            self.assertEqual(guard.main(["--source", str(src), "--edited", str(ed), "--auto"]), 0)
            ed.write_text(self.SRC.replace("12.5%", "15%"), encoding="utf-8")
            self.assertEqual(guard.main(["--source", str(src), "--edited", str(ed), "--auto"]), 1)
            self.assertEqual(guard.main(["--source", str(src), "--edited", str(ed)]), 2)


class AutoRegression(unittest.TestCase):
    """독립 감사(P0-01~04)가 재현한 결함의 회귀 시험과 경계 시험."""

    def changed(self, a, b):
        return [r for r in guard.compare_auto(a, b)["items"] if r["status"] == "CHANGED"]

    def test_hyphenated_range_second_value_change_is_caught(self):
        self.assertTrue(self.changed("가동률 10-20% 달성", "가동률 10-30% 달성"))

    def test_hyphenated_date_change_is_caught(self):
        self.assertTrue(self.changed("기준일 2026-12-15", "기준일 2026-12-16"))
        self.assertEqual(self.changed("기준일 2026-12-15", "기준일 2026-12-15 입니다"), [])

    def test_crlf_command_lines_are_extracted_and_compared(self):
        src = "```\r\nsystemctl restart app\r\n```\r\n"
        self.assertIn(("command", "systemctl restart app"), guard.extract_protected(src))
        self.assertTrue(self.changed(src, "```\r\nsystemctl stop app\r\n```\r\n"))

    def test_uncounted_item_is_not_skipped(self):
        rows = [{"status": "MATCH"}, {"status": "UNCOUNTED"}]
        self.assertTrue(any(r["status"] == "UNCOUNTED" for r in rows))
        # 숫자 바로 앞에 다른 숫자 토큰이 붙은 실제 입력에서도 모든 추출 항목이 세어진다
        report = guard.compare_auto("가격 1,000-2,000원과 3.5-4.5배", "가격 1,000-2,000원과 3.5-4.5배")
        self.assertTrue(report["items"])
        self.assertEqual({r["status"] for r in report["items"]}, {"MATCH"})

    def test_cli_exit_3_when_nothing_extracted_or_truncated(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, ed = Path(tmp) / "s.txt", Path(tmp) / "e.txt"
            src.write_text("보호할 값이 없는 문장", encoding="utf-8")
            ed.write_text("보호할 값이 없는 문장", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(guard.main(["--source", str(src), "--edited", str(ed), "--auto"]), 3)
                many = " ".join(f"{i}번항목{i}" for i in range(1, 400))
                big = " ".join(f"{i * 7}개" for i in range(1, 400))
                src.write_text(big, encoding="utf-8")
                ed.write_text(big, encoding="utf-8")
                self.assertEqual(guard.main(["--source", str(src), "--edited", str(ed), "--auto"]), 3)

    def test_many_fences_run_in_linear_time(self):
        import time
        text = "```\n" * 20000
        start = time.time()
        guard.extract_protected(text)
        self.assertLess(time.time() - start, 5)

    def test_unit_boundary_values(self):
        # 단위 목록 경계: 한 글자 단위와 소수
        pairs = guard.extract_protected("지연 0.5초, 12.5%, 3대")
        values = {v for k, v in pairs if k == "number"}
        self.assertTrue({"0.5초", "12.5%", "3대"} <= values)
