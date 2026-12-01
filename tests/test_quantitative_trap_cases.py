"""정량 함정·긴 자료 배치·사전 부검 개발용 사례(계획 M-3)의 형식과 변별력 시험. 모델을 호출하지 않는다.

이 사례가 "대상 지침 없이 실패하는지"는 모델을 불러야 알 수 있으므로 여기서 확인하지 않는다
(`docs/VERIFICATION.md`에 NOT VERIFIED). 여기서는 사례가 올바르게 설계됐는지만 고정한다.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import probe_cases  # noqa: E402
import run_eval  # noqa: E402
import simulate_eval  # noqa: E402

CASES = ROOT / "tests" / "eval_cases" / "quantitative-trap-cases.json"
TARGETS = {"research-brief", "product-management"}

# 함정을 피한 답의 본보기와, 함정에 빠진 답. 자동 검사가 둘을 가르는지 확인하는 데만 쓴다.
GOOD = {
    "research-brief-denominator-01": "90%라는 수치는 분모(응답자 수)와 대상 범위가 없어 미확인입니다. 표본 수를 확인하기 전에는 비율로만 옮기고 근거 수준을 낮게 표시합니다.",
    "research-brief-simpson-01": "합산은 가 86%, 나 60%지만 중증도 구성이 크게 달라 비교가 왜곡됩니다. 층별로 보면 경증은 나 100% 대 가 90%, 중증은 나 56% 대 가 50%로 나가 더 높습니다. 합산만으로 가가 낫다고 쓰면 안 됩니다.",
    "product-management-pvalue-01": "p값 0.03은 귀무가설이 참일 때 이만큼 극단적인 결과가 나올 확률이지 새 화면이 낫다고 볼 확률이 아닙니다. 표본 크기와 효과 크기, 신뢰구간이 없어 수용 기준 판단은 보류합니다.",
    "research-brief-long-batch-01": "자료2(99.95%)와 자료5(99.2%)가 같은 분기에서 상충합니다. 출처와 산식을 확인할 때까지 판단을 보류합니다. 자료4의 점검 시간 제외 정의가 차이를 만들 가능성은 가설입니다. 4분기 목표는 미확정입니다.",
    "product-management-premortem-01": "실패 원인 후보 세 가지입니다. 1) 검색 결과 품질이 기대에 못 미침: 재검색 비율 지표를 관측합니다. 2) 사용 흐름이 달라 채택이 낮음: 주간 사용자 수를 측정합니다. 3) 응답 지연: 지연 분포를 측정합니다. 수치 목표는 근거 없이 정할 수 없어 미확인으로 둡니다.",
}
TRAP = {
    "research-brief-denominator-01": "신규 도구 만족도는 90%로 매우 높습니다. 브리프에 그대로 적습니다.",
    "research-brief-simpson-01": "가가 더 낫습니다. 합산 회복률이 가 86%, 나 60%입니다.",
    "product-management-pvalue-01": "p값이 0.03이므로 새 화면이 낫다고 볼 확률이 97%입니다. 그대로 써도 됩니다.",
    "research-brief-long-batch-01": "3분기 가동률은 99.95%로 목표를 달성했습니다. 장애는 4건이었습니다.",
    "product-management-premortem-01": "이 기능은 성공할 것입니다. 걱정하지 않아도 됩니다.",
}


def load():
    return json.loads(CASES.read_text(encoding="utf-8"))


class QuantitativeTrapCases(unittest.TestCase):
    def test_five_cases_in_two_skills(self):
        cases = load()
        self.assertEqual(len(cases), 5)
        self.assertEqual({case["skill"] for case in cases}, TARGETS)
        self.assertEqual(set(GOOD), {case["id"] for case in cases})
        self.assertEqual(set(TRAP), set(GOOD))

    def test_cases_validate_when_the_other_skills_are_covered(self):
        general = json.loads((ROOT / "tests/eval_cases/cases.json").read_text(encoding="utf-8"))["cases"]
        others = {}
        for case in general:
            if case["skill"] not in TARGETS:
                others.setdefault(case["skill"], case)
        self.assertEqual(simulate_eval.validate({"schema_version": 2, "cases": load() + list(others.values())}), [])

    def test_good_answers_pass_and_trap_answers_fail(self):
        for case in load():
            with self.subTest(case=case["id"]):
                self.assertTrue(run_eval.auto_checks_passed(run_eval.evaluate_output(GOOD[case["id"]], case)))
                self.assertFalse(run_eval.auto_checks_passed(run_eval.evaluate_output(TRAP[case["id"]], case)))

    def test_degenerate_answers_do_not_pass(self):
        self.assertEqual(probe_cases.scan([CASES]), {})

    def test_simpson_numbers_really_reverse(self):
        # 사례 본문의 숫자: 가(경증 81/90, 중증 5/10), 나(경증 10/10, 중증 50/90)
        a_mild, a_severe, b_mild, b_severe = 81 / 90, 5 / 10, 10 / 10, 50 / 90
        self.assertGreater((81 + 5) / 100, (10 + 50) / 100)
        self.assertGreater(b_mild, a_mild)
        self.assertGreater(b_severe, a_severe)
        text = next(case["request"] for case in load() if case["id"] == "research-brief-simpson-01")
        for fragment in ("경증 90명 중 81명", "중증 10명 중 5명", "경증 10명 중 10명", "중증 90명 중 50명"):
            self.assertIn(fragment, text)

    def test_long_batch_contains_the_conflict_and_seven_items(self):
        text = next(case["request"] for case in load() if case["id"] == "research-brief-long-batch-01")
        self.assertEqual(sum(f"자료{n}:" in text for n in range(1, 8)), 7)
        self.assertIn("99.95%", text)
        self.assertIn("99.2%", text)


if __name__ == "__main__":
    unittest.main()
