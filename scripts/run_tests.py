#!/usr/bin/env python3
"""tests/ 를 실행하고 실행 수를 확인한다. 테스트 0건이거나 skip이 있으면 실패로 본다.

저장소 전체 실행에는 하한도 적용한다. 테스트 파일이나 테스트가 조용히 빠지면 종료 코드 0과
"skip 0"만으로는 드러나지 않기 때문이다. 테스트를 의도적으로 줄였다면 아래 값을 함께 낮춘다.
"""
import argparse
import sys
import unittest
from pathlib import Path

MIN_TEST_FILES = 33
MIN_TESTS = 630


def _select(suite, keyword):
    """테스트 id에 keyword가 든 것만 남긴 새 묶음을 만든다."""
    chosen = unittest.TestSuite()
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            chosen.addTests(_select(item, keyword))
        elif keyword in item.id():
            chosen.addTest(item)
    return chosen


def run(start_dir, min_files=0, min_tests=0, pattern="test*.py", keyword=None):
    # top_level_dir을 시작 폴더로 고정한다. Python 3.11 이하에서는 __init__.py가 없는
    # 임시 디렉터리를 discover()에 넘기면 "not importable" 오류가 난다.
    start = Path(start_dir)
    suite = unittest.defaultTestLoader.discover(str(start), pattern=pattern, top_level_dir=str(start))
    if keyword:
        suite = _select(suite, keyword)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    print(f"실행 {result.testsRun}건, 실패 {len(result.failures) + len(result.errors)}건, skip {len(result.skipped)}건")
    # 실패가 예정된 시험(expectedFailure)도 통과로 세지 않는다.
    ok = result.wasSuccessful() and result.testsRun > 0 and not result.skipped and not result.expectedFailures
    files = len(list(start.glob("test*.py")))
    if files < min_files or result.testsRun < min_tests:
        print(f"하한 미달: 테스트 파일 {files}개(최소 {min_files}), 실행 {result.testsRun}건(최소 {min_tests})")
        ok = False
    return 0 if ok else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="tests/를 실행한다. 0건과 skip은 실패다.")
    parser.add_argument("--file", help="이 파일 이름 패턴만 실행(예: test_eval_harness.py). 하한은 적용하지 않는다")
    parser.add_argument("-k", dest="keyword", help="테스트 id에 이 문자열이 든 것만 실행. 하한은 적용하지 않는다")
    args = parser.parse_args(argv)
    tests = Path(__file__).resolve().parent.parent / "tests"
    if args.file or args.keyword:
        return run(tests, pattern=args.file or "test*.py", keyword=args.keyword)
    return run(tests, MIN_TEST_FILES, MIN_TESTS)


if __name__ == "__main__":
    sys.exit(main())
