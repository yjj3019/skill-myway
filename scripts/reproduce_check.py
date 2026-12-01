#!/usr/bin/env python3
"""검증 실행의 재현성을 확인한다.

저장소 검사와 테스트를 모두 실행한 뒤 두 가지를 본다. 추적 파일이 바뀌지 않았는지는
`git diff --exit-code HEAD --`로, 실행 중에 새 파일이 생기지 않았는지는 실행 전후의 미추적 파일 목록
(`git ls-files --others --exclude-standard`)을 비교해 확인한다. 검증 명령이 추적 파일을 바꾸거나 저장소에
새 파일을 남기면 그 실행은 재현 가능한 기준이 아니므로 실패로 본다. `.gitignore`가 덮는 생성물과 실행
전부터 있던 미추적 파일은 세지 않는다. 한 단계가 실패해도 나머지를 계속 실행한다(fail-fast 없음).
"""
import subprocess
import sys
from pathlib import Path

STEPS = (
    ("검사", "scripts/validate_repo.py"),
    ("테스트", "scripts/run_tests.py"),
)
DIFF_NAME = "작업 트리 변경"
NEW_FILE_NAME = "새 미추적 파일"
LIST_NAME = "미추적 파일 목록 확인 불가"
UNTRACKED = ["git", "ls-files", "--others", "--exclude-standard", "-z"]


def untracked(root):
    """미추적 파일 이름의 집합. Git이 목록을 주지 못하면 None(없음으로 읽지 않는다)."""
    try:
        result = subprocess.run(UNTRACKED, cwd=str(root), capture_output=True)
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return {name for name in (result.stdout or b"").split(b"\0") if name}


def run(root):
    root = Path(root)
    failed = []
    before = untracked(root)
    for name, script in STEPS:
        result = subprocess.run([sys.executable, script], cwd=str(root))
        if result.returncode != 0:
            failed.append(name)
    diff = subprocess.run(["git", "diff", "--exit-code", "HEAD", "--"], cwd=str(root))
    if diff.returncode != 0:
        failed.append(DIFF_NAME)
    after = untracked(root)
    if before is None or after is None:
        failed.append(LIST_NAME)
    else:
        created = sorted(after - before)
        if created:
            failed.append(NEW_FILE_NAME)
            for name in created[:20]:
                print(f"  새 파일: {name.decode('utf-8', 'replace')}")
            if len(created) > 20:
                print(f"  ... 외 {len(created) - 20}개")
    if failed:
        print(f"재현 확인 실패: {' · '.join(failed)}")
        print("검증 실행이 추적 파일을 바꾸거나 새 파일을 남기면 재현 가능한 기준이 아니므로 실패로 본다.")
        return 1
    print("재현 확인 통과: 검사·테스트 실행 후 추적 파일 변경과 새 미추적 파일 없음")
    return 0


if __name__ == "__main__":
    sys.exit(run(Path(__file__).resolve().parent.parent))
