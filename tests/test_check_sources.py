import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugins/myway/skills/research-brief/scripts/check_sources.py"
SPEC = importlib.util.spec_from_file_location("rb_check_sources", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

BRIEF = "기준일 2099-01-01. 근거: https://example.com/a, https://example.org/b/ , https://example.net/c#frag."


def jsonl(*events) -> str:
    return "\n".join(json.dumps(e, ensure_ascii=False) for e in events)


def tool_use(i, name, **inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": name, "input": inp}]}}


def tool_result(i, text):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i, "content": text}]}}


class Canonical(unittest.TestCase):
    def test_equivalent_forms_match(self):
        a = MODULE.canonical("https://Example.com/a/?utm_source=x#top")
        self.assertEqual(a, MODULE.canonical("http://example.com/a"))
        self.assertNotEqual(MODULE.canonical("https://example.com/a?id=1"), MODULE.canonical("https://example.com/a?id=2"))


class Check(unittest.TestCase):
    def test_text_log(self):
        log = "# 연 주소\nhttps://example.com/a\nhttps://example.org/b\n"
        r = MODULE.check(BRIEF, log)
        by = {row["url"]: row["status"] for row in r["rows"]}
        self.assertEqual(by["https://example.com/a"], "열람 기록 있음")
        self.assertEqual(by["https://example.org/b/"], "열람 기록 있음")
        self.assertEqual(by["https://example.net/c#frag"], "열람 기록 없음")
        self.assertEqual(r["not_opened"], 1)

    def test_transcript_distinguishes_open_search_and_none(self):
        log = jsonl(tool_use("1", "WebFetch", url="https://example.com/a", prompt="p"),
                    tool_use("2", "WebSearch", query="q"),
                    tool_result("2", "결과: https://example.org/b 와 https://other.test/z"))
        r = MODULE.check(BRIEF, log)
        by = {row["url"]: row["status"] for row in r["rows"]}
        self.assertEqual(r["log_format"], "대화 기록(JSONL)")
        self.assertEqual(by["https://example.com/a"], "열람 기록 있음")
        self.assertEqual(by["https://example.org/b/"], "검색 결과에만 있음")
        self.assertEqual(by["https://example.net/c#frag"], "열람 기록 없음")

    def test_search_tool_input_url_is_not_an_open(self):
        log = jsonl(tool_use("1", "WebSearch", query="https://example.com/a"))
        self.assertEqual(MODULE.check("기준일 2099-01-01 https://example.com/a", log)["rows"][0]["status"], "열람 기록 없음")

    def test_reference_date_flag(self):
        self.assertFalse(MODULE.check("https://example.com/a", "https://example.com/a")["has_reference_date"])
        self.assertTrue(MODULE.check("2099-01-01 https://example.com/a", "https://example.com/a")["has_reference_date"])


class Cli(unittest.TestCase):
    def run_cli(self, brief, log):
        with tempfile.TemporaryDirectory() as tmp:
            b, o = Path(tmp) / "b.md", Path(tmp) / "o.txt"
            b.write_text(brief, encoding="utf-8")
            o.write_text(log, encoding="utf-8")
            import contextlib, io
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return MODULE.main(["--brief", str(b), "--opened", str(o)])

    def test_exit_codes(self):
        self.assertEqual(self.run_cli("기준일 2099-01-01 https://example.com/a", "https://example.com/a"), 0)
        self.assertEqual(self.run_cli("기준일 2099-01-01 https://example.com/a", "https://example.com/other"), 1)
        self.assertEqual(self.run_cli("주소 없음", "https://example.com/a"), 2)

    def test_missing_file_is_input_error(self):
        self.assertEqual(MODULE.main(["--brief", "nope.md", "--opened", "nope.txt"]), 2)


class Regression(unittest.TestCase):
    """독립 감사 P0-09: 잘린 JSONL과 다른 필드의 주소."""

    def test_truncated_jsonl_stays_jsonl_and_search_results_are_not_opened(self):
        good = jsonl(tool_use("2", "WebSearch", query="q"), tool_result("2", "결과 https://example.org/b"))
        truncated = good + '\n{"type": "assistant", "message": {"content": [{"type": "tool_use", "na'
        brief = "기준일 2099-01-01 https://example.org/b"
        r = MODULE.check(brief, truncated)
        self.assertEqual(r["log_format"], "대화 기록(JSONL)")
        self.assertEqual(r["rows"][0]["status"], "검색 결과에만 있음")
        self.assertEqual(r["unparsed_log_lines"], 1)

    def test_url_in_prompt_field_is_not_an_open(self):
        log = jsonl(tool_use("1", "WebFetch", url="https://example.com/a", prompt="참고 https://example.net/c 도 보라"))
        r = MODULE.check("기준일 2099-01-01 https://example.com/a https://example.net/c", log)
        by = {x["url"]: x["status"] for x in r["rows"]}
        self.assertEqual(by["https://example.com/a"], "열람 기록 있음")
        self.assertEqual(by["https://example.net/c"], "열람 기록 없음")


if __name__ == "__main__":
    unittest.main()
