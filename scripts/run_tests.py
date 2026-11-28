#!/usr/bin/env python3
"""tests/ 를 실행하고 실행 수를 확인한다. 테스트 0건이거나 skip이 있으면 실패로 본다.

저장소 전체 실행에는 하한도 적용한다. 테스트 파일이나 테스트가 조용히 빠지면 종료 코드 0과
"skip 0"만으로는 드러나지 않기 때문이다. 테스트를 의도적으로 줄였다면 아래 값을 함께 낮춘다.
"""
import sys
import unittest
from pathlib import Path

MIN_TEST_FILES = 28
MIN_TESTS = 490


def run(start_dir, min_files=0, min_tests=0):
    # top_level_dir을 시작 폴더로 고정한다. Python 3.11 이하에서는 __init__.py가 없는
    # 임시 디렉터리를 discover()에 넘기면 "not importable" 오류가 난다.
    start = Path(start_dir)
    suite = unittest.defaultTestLoader.discover(str(start), top_level_dir=str(start))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    print(f"실행 {result.testsRun}건, 실패 {len(result.failures) + len(result.errors)}건, skip {len(result.skipped)}건")
    ok = result.wasSuccessful() and result.testsRun > 0 and not result.skipped
    files = len(list(start.glob("test*.py")))
    if files < min_files or result.testsRun < min_tests:
        print(f"하한 미달: 테스트 파일 {files}개(최소 {min_files}), 실행 {result.testsRun}건(최소 {min_tests})")
        ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(run(Path(__file__).resolve().parent.parent / "tests", MIN_TEST_FILES, MIN_TESTS))
