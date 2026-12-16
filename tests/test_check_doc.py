import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugins/myway/skills/document-authoring/scripts/check_doc.py"
SPEC = importlib.util.spec_from_file_location("da_check_doc", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

GOOD = """# 제목

## 설치 절차

1. 준비한다.

```bash
echo hi
```

## 확인

결과가 정상이면 끝난다.

## 문제 해결

실패하면 롤백한다.
"""


def run(text, commands=False, extra=()):
    with tempfile.TemporaryDirectory() as tmp:
        for rel in extra:
            (Path(tmp) / rel).parent.mkdir(parents=True, exist_ok=True)
            (Path(tmp) / rel).write_text("x", encoding="utf-8")
        path = Path(tmp) / "doc.md"
        path.write_text(text, encoding="utf-8")
        return MODULE.check(path, commands=commands)


class Check(unittest.TestCase):
    def test_good_document_is_clean(self):
        r = run(GOOD)
        self.assertEqual((r["errors"], r["warnings"]), ([], []))

    def test_unclosed_fence_is_error(self):
        self.assertTrue(any("닫히지" in e for e in run("# 제목\n\n```bash\necho hi\n")["errors"]))

    def test_table_column_mismatch_is_error(self):
        r = run("# 제목\n\n| a | b |\n|---|---|\n| 1 |\n")
        self.assertTrue(any("열 수" in e for e in r["errors"]))

    def test_table_consistent_ok(self):
        self.assertEqual(run("# 제목\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")["errors"], [])

    def test_relative_link_must_exist_external_ignored(self):
        text = "# 제목\n\n본문 [없음](missing.md) [있음](ok.md) [웹](https://example.com) [앵커](#x) ![img](img/a.png)\n"
        r = run(text, extra=["ok.md"])
        self.assertEqual(sorted(e.split(": ")[-1] for e in r["errors"]), ["img/a.png", "missing.md"])

    def test_links_inside_code_blocks_are_ignored(self):
        self.assertEqual(run("# 제목\n\n```md\n[x](nope.md)\n```\n")["errors"], [])

    def test_heading_skip_multiple_h1_and_empty_section(self):
        r = run("# 하나\n\n### 건너뜀\n\n본문\n\n# 둘\n\n## 빈 절\n\n## 다음\n\n내용\n")
        joined = " ".join(r["warnings"])
        for needle in ("건너뛴다", "H1이 여러", "비어 있다"):
            self.assertIn(needle, joined)

    def test_placeholder_warning(self):
        self.assertTrue(any("자리표시자" in w for w in run("# 제목\n\nTODO 채우기\n")["warnings"]))

    def test_procedure_without_verify_or_failure(self):
        r = run("# 제목\n\n## 설치 절차\n\n1. 설치한다.\n")
        joined = " ".join(r["warnings"])
        self.assertIn("확인하는 방법", joined)
        self.assertIn("실패했을 때", joined)

    def test_non_procedure_doc_not_flagged(self):
        self.assertEqual(run("# 개요\n\n설명만 있는 문서다.\n")["warnings"], [])

    def test_commands_info_is_optional_and_not_an_error(self):
        text = "# 제목\n\n```bash\nno-such-tool-xyz --flag\ncd /tmp\n```\n"
        self.assertEqual(run(text)["info"], [])
        r = run(text, commands=True)
        self.assertEqual(r["errors"], [])
        self.assertTrue(any("no-such-tool-xyz" in i for i in r["info"]))
        self.assertFalse(any("`cd`" in i for i in r["info"]))

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            good, bad = Path(tmp) / "g.md", Path(tmp) / "b.md"
            good.write_text(GOOD, encoding="utf-8")
            bad.write_text("# 제목\n\n```\n", encoding="utf-8")
            self.assertEqual(MODULE.main([str(good)]), 0)
            self.assertEqual(MODULE.main([str(bad)]), 1)
            self.assertEqual(MODULE.main([str(Path(tmp) / "none.md")]), 2)


class Regression(unittest.TestCase):
    """독립 감사 P0-15."""

    def run_doc(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "d.md"
            p.write_text(text, encoding="utf-8")
            return MODULE.check(p)

    def test_one_line_fence_is_not_an_unclosed_block(self):
        r = self.run_doc("# 제목\n\n본문\n\n```python print(1)```\n\n다음 문장\n")
        self.assertEqual(r["errors"], [])

    def test_link_inside_inline_code_is_not_checked(self):
        r = self.run_doc("# 제목\n\n문법은 `[x](nope.md)` 처럼 쓴다\n")
        self.assertEqual(r["errors"], [])
        r = self.run_doc("# 제목\n\n실제 [x](nope.md) 링크\n")
        self.assertEqual(len(r["errors"]), 1)

    def test_empty_document_is_rejected(self):
        with self.assertRaises(ValueError):
            self.run_doc("  \n\n")

    def test_many_headings_run_in_linear_time(self):
        import time
        text = "".join(f"## 절 {i}\n내용\n" for i in range(20000))
        start = time.time()
        self.run_doc("# 제목\n" + text)
        self.assertLess(time.time() - start, 10)


if __name__ == "__main__":
    unittest.main()
