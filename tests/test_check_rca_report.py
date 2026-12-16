import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins/myway/skills/incident-rca/scripts/check_rca_report.py"
SPEC = importlib.util.spec_from_file_location("check_rca_report", SCRIPT)
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)

GOOD = """## 1. 요약
- 증상 한 줄: 목록 조회 시간 초과
- 영향 범위와 지속 시간: 일부 요청, 약 40분 지속
- 신뢰도: 중간
## 2. 영향
| 구분 | 내용 |
|---|---|
| 기간 | 09:00~09:40 KST |
## 3. 타임라인
| 시각 | 사건 | 근거 | 확실성 |
|---|---|---|---|
| 2099-01-01 09:00 KST | 경보 탐지 | 경보 기록 | 높음 |
| 2099-01-01 09:10 KST | 보고 | 채널 | 높음 |
| 2099-01-01 09:40 KST | 완화 | 변경 기록 | 높음 |
## 4. 확인된 사실
1. 오류율 증가 (배포 기록)
2. 시간 초과 발생 (로그)
## 5. 가설과 검증
| 가설 | 지지 증거 | 반증 | 검증 방법 | 판정 |
|---|---|---|---|---|
| 설정 변경 | 변경 직후 시작 | 없음 | 되돌림 | 채택 |
## 7. 조치와 재발 방지
| 구분 | 조치 | 확인 방법 | 상태 |
|---|---|---|---|
| 즉시 완화 | 제한 | 지표 확인 | 완료 |
"""


def codes(text):
    return [x["code"] for x in M.check(text)[0]]


class Check(unittest.TestCase):
    def test_good_report_is_clean(self):
        self.assertEqual(codes(GOOD), [])

    def test_elapsed_mismatch(self):
        self.assertEqual(codes(GOOD.replace("약 40분 지속", "총 90분 지속")), ["elapsed-mismatch"])

    def test_elapsed_matches_any_pair_not_only_span(self):
        self.assertEqual(codes(GOOD.replace("약 40분 지속", "탐지 후 10분 경과")), [])

    def test_missing_date_blocks_calculation(self):
        text = GOOD.replace("2099-01-01 09:10 KST", "09:10 KST")
        got = codes(text)
        self.assertIn("timeline-date-missing", got)
        self.assertIn("elapsed-premise-missing", got)

    def test_order_and_timezone(self):
        text = GOOD.replace("2099-01-01 09:10 KST", "2099-01-01 08:00 KST")
        self.assertIn("timeline-order", codes(text))
        self.assertIn("timeline-tz-mixed", codes(GOOD.replace("09:10 KST", "09:10 UTC")))

    def test_midnight_crossing_uses_dates(self):
        text = GOOD.replace("2099-01-01 09:40 KST", "2099-01-02 00:10 KST")
        self.assertEqual(codes(text.replace("약 40분 지속", "약 15시간 지속")), [])
        self.assertEqual(codes(text.replace("약 40분 지속", "약 5시간 지속")), ["elapsed-mismatch"])

    def test_evidence_facts_hypothesis_confidence_actions(self):
        text = (GOOD.replace("| 경보 기록 |", "| 확인 필요 |")
                .replace("1. 오류율 증가 (배포 기록)", "1. 오류율 증가")
                .replace("| 설정 변경 | 변경 직후 시작 |", "| 설정 변경 |  |")
                .replace("신뢰도: 중간", "신뢰도: 높음").replace("2. 시간 초과 발생 (로그)\n", "")
                .replace("| 지표 확인 | 완료 |", "|  | 완료 |"))
        got = codes(text)
        for code in ("timeline-no-evidence", "fact-no-source", "hypothesis-no-support", "confidence-thin", "action-done-unchecked"):
            self.assertIn(code, got)

    def test_unsupported_format_is_exit_2_not_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "r.md"
            p.write_text("# 그냥 문서\n내용", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(M.main([str(p)]), 2)
                p.write_text(GOOD, encoding="utf-8")
                self.assertEqual(M.main([str(p)]), 0)
                p.write_text(GOOD.replace("약 40분 지속", "총 90분 지속"), encoding="utf-8")
                self.assertEqual(M.main([str(p)]), 1)
                self.assertEqual(M.main([str(Path(tmp) / "none.md")]), 2)


class Regression(unittest.TestCase):
    """독립 감사(P0-05~07)가 재현한 결함의 회귀 시험."""

    def test_invalid_times_do_not_crash(self):
        for bad in ("2099-01-01 24:00 KST", "2099-02-30 09:00 KST", "2099-01-01 09:00 +99:99"):
            text = GOOD.replace("2099-01-01 09:10 KST", bad)
            got = codes(text)
            self.assertIn("timeline-time-invalid", got, bad)

    def test_hours_and_minutes_are_summed(self):
        text = GOOD.replace("2099-01-01 09:40 KST", "2099-01-01 11:30 KST").replace("약 40분 지속", "총 2시간 30분 지속")
        self.assertEqual(codes(text), [])
        self.assertIn("elapsed-mismatch", codes(text.replace("2시간 30분", "3시간 30분")))

    def test_time_column_is_found_by_header_not_position(self):
        text = GOOD.replace("| 시각 | 사건 | 근거 | 확실성 |", "| 순번 | 시각 | 사건 | 근거 |").replace("|---|---|---|---|\n| 2099-01-01 09:00 KST | 경보 탐지 | 경보 기록 | 높음 |", "|---|---|---|---|\n| 1 | 2099-01-01 09:00 KST | 경보 탐지 | 경보 기록 |")
        text = text.replace("| 2099-01-01 09:10 KST | 보고 | 채널 | 높음 |", "| 2 | 2099-01-01 08:10 KST | 보고 | 채널 |").replace("| 2099-01-01 09:40 KST | 완화 | 변경 기록 | 높음 |", "| 3 | 2099-01-01 09:40 KST | 완화 | 변경 기록 |")
        self.assertIn("timeline-order", codes(text))

    def test_cli_never_raises_on_invalid_time(self):
        import tempfile, contextlib, io
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "r.md"
            p.write_text(GOOD.replace("2099-01-01 09:10 KST", "2099-01-01 24:00 KST"), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(M.main([str(p)]), 1)


if __name__ == "__main__":
    unittest.main()
