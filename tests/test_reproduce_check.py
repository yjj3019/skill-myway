import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import reproduce_check


def completed(returncode, stdout=b""):
    return subprocess.CompletedProcess([], returncode, stdout=stdout)


def run_with(returns):
    """ls-files(전) → 검사 → 테스트 → diff → ls-files(후) 순서의 결과를 넣고 실행한다."""
    with mock.patch.object(reproduce_check.subprocess, "run", side_effect=returns) as run, \
            contextlib.redirect_stdout(io.StringIO()) as out:
        code = reproduce_check.run(".")
    return code, run, out.getvalue()


class ReproduceCheckTests(unittest.TestCase):
    def test_all_steps_pass_and_clean_tree_returns_zero(self):
        code, run, _ = run_with([completed(0)] * 5)
        self.assertEqual(code, 0)
        self.assertEqual(run.call_count, 5)
        self.assertEqual(run.call_args_list[0].args[0], reproduce_check.UNTRACKED)
        self.assertEqual(run.call_args_list[1].args[0][1], "scripts/validate_repo.py")
        self.assertEqual(run.call_args_list[2].args[0][1], "scripts/run_tests.py")
        self.assertEqual(run.call_args_list[3].args[0], ["git", "diff", "--exit-code", "HEAD", "--"])
        self.assertEqual(run.call_args_list[4].args[0], reproduce_check.UNTRACKED)
        for call in run.call_args_list:
            self.assertEqual(call.kwargs["cwd"], str(Path(".")))

    def test_failed_test_reports_each_step_and_returns_one(self):
        code, _, _ = run_with([completed(0), completed(0), completed(1), completed(0), completed(0)])
        self.assertEqual(code, 1)

    def test_tracked_changes_after_run_fail(self):
        code, _, _ = run_with([completed(0), completed(0), completed(0), completed(1), completed(0)])
        self.assertEqual(code, 1)

    def test_later_steps_run_even_after_failure(self):
        code, run, _ = run_with([completed(0), completed(1), completed(1), completed(1), completed(0)])
        self.assertEqual(code, 1)
        self.assertEqual(run.call_count, 5)

    def test_file_created_during_the_run_fails_and_is_named(self):
        # git diff는 추적 파일만 본다. 검증이 새 파일을 남겨도 예전에는 통과했다.
        code, _, out = run_with([completed(0, b"wip.txt\0"), completed(0), completed(0), completed(0),
                                 completed(0, b"wip.txt\0left-behind.json\0")])
        self.assertEqual(code, 1)
        self.assertIn(reproduce_check.NEW_FILE_NAME, out)
        self.assertIn("left-behind.json", out)
        self.assertNotIn("새 파일: wip.txt", out)

    def test_untracked_file_present_before_the_run_is_not_counted(self):
        code, _, _ = run_with([completed(0, b"wip.txt\0"), completed(0), completed(0), completed(0),
                               completed(0, b"wip.txt\0")])
        self.assertEqual(code, 0)

    def test_unreadable_untracked_list_is_a_failure_not_an_empty_list(self):
        for returns in ([completed(128)] + [completed(0)] * 4, [completed(0)] * 4 + [completed(128)]):
            code, _, out = run_with(returns)
            self.assertEqual(code, 1)
            self.assertIn(reproduce_check.LIST_NAME, out)

    def test_missing_git_is_a_failure(self):
        returns = [OSError("no git"), completed(0), completed(0), completed(0), completed(0)]
        code, _, out = run_with(returns)
        self.assertEqual(code, 1)
        self.assertIn(reproduce_check.LIST_NAME, out)


if __name__ == "__main__":
    unittest.main()
