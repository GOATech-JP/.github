import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts", "branch-cleanup"))

import cleanup  # noqa: E402


REPOSITORY = "example/project"
HEAD_SHA = "a" * 40


def event(branch="feature/task", merged=True, head_repo=REPOSITORY, base_repo=REPOSITORY):
    return {
        "action": "closed",
        "pull_request": {
            "number": 12,
            "merged": merged,
            "head": {
                "ref": branch,
                "sha": HEAD_SHA,
                "repo": {"full_name": head_repo} if head_repo else None,
            },
            "base": {
                "ref": "main",
                "repo": {"full_name": base_repo} if base_repo else None,
            },
        },
    }


class FakeAPI:
    def __init__(
        self,
        default_branch="main",
        branch_shas=None,
        open_pulls=None,
        failures=None,
    ):
        self.default_branch = default_branch
        self.branch_shas = list(branch_shas or [HEAD_SHA, HEAD_SHA])
        self.open_pulls = list(open_pulls or [])
        self.failures = failures or {}
        self.calls = []
        self.delete_calls = []

    def get_open_pulls(self, repository, owner, branch):
        return self.request(
            "GET",
            f"repos/{repository}/pulls",
            {"state": "open", "head": f"{owner}:{branch}", "per_page": 100, "page": 1},
        )

    def request(self, method, path, params=None):
        self.calls.append((method, path, params))
        if (method, path) in self.failures:
            raise cleanup.GitHubAPIError("simulated API failure")
        if method == "GET" and path == f"repos/{REPOSITORY}":
            return {"default_branch": self.default_branch}
        if method == "GET" and path.startswith(f"repos/{REPOSITORY}/branches/"):
            if not self.branch_shas:
                raise cleanup.GitHubAPIError("no branch response configured")
            return {"commit": {"sha": self.branch_shas.pop(0)}}
        if method == "GET" and path == f"repos/{REPOSITORY}/pulls":
            return self.open_pulls
        if method == "GET" and path == f"repos/{REPOSITORY}/pulls":
            return self.open_pulls
        if method == "DELETE":
            self.delete_calls.append(path)
            return None
        raise AssertionError(f"Unexpected request: {method} {path}")


class BranchCleanupTests(unittest.TestCase):
    def run_cleanup(self, payload=None, api=None, dry_run=False):
        fake = api or FakeAPI()
        result = cleanup.cleanup(event() if payload is None else payload, fake, REPOSITORY, dry_run)
        return result, fake

    def assert_not_deleted(self, result, api):
        self.assertNotEqual(result.status, "deleted")
        self.assertEqual(api.delete_calls, [])

    def test_normal_merged_work_branch_is_deleted(self):
        result, api = self.run_cleanup()
        self.assertEqual(result.status, "deleted")
        self.assertEqual(api.delete_calls, [f"repos/{REPOSITORY}/git/refs/heads/feature/task"])

    def test_dry_run_reports_ready_without_deleting(self):
        result, api = self.run_cleanup(dry_run=True)
        self.assertEqual(result.status, "dry-run")
        self.assertEqual(api.delete_calls, [])

    def test_integration_branches_are_never_deleted(self):
        for branch in sorted(cleanup.INTEGRATION_BRANCHES):
            with self.subTest(branch=branch):
                result, api = self.run_cleanup(event(branch=branch))
                self.assertEqual(result.status, "skipped")
                self.assertIn("integration branch", result.reason)
                self.assert_not_deleted(result, api)

    def test_default_branch_is_never_deleted(self):
        result, api = self.run_cleanup(event(branch="release"), FakeAPI(default_branch="release"))
        self.assertEqual(result.status, "skipped")
        self.assertIn("default branch", result.reason)
        self.assert_not_deleted(result, api)

    def test_closed_unmerged_pr_is_not_deleted(self):
        result, api = self.run_cleanup(event(merged=False))
        self.assertEqual(result.status, "skipped")
        self.assertIn("not merged", result.reason)
        self.assert_not_deleted(result, api)
        self.assertEqual(api.calls, [])

    def test_fork_source_branch_is_not_deleted(self):
        result, api = self.run_cleanup(event(head_repo="contributor/project"))
        self.assertEqual(result.status, "skipped")
        self.assertIn("not the same repository", result.reason)
        self.assert_not_deleted(result, api)
        self.assertEqual(api.calls, [])

    def test_branch_advanced_after_merge_is_not_deleted(self):
        newer_sha = "b" * 40
        result, api = self.run_cleanup(api=FakeAPI(branch_shas=[newer_sha]))
        self.assertEqual(result.status, "skipped")
        self.assertIn("newer than", result.reason)
        self.assert_not_deleted(result, api)

    def test_branch_advanced_during_validation_is_not_deleted(self):
        newer_sha = "c" * 40
        result, api = self.run_cleanup(api=FakeAPI(branch_shas=[HEAD_SHA, newer_sha]))
        self.assertEqual(result.status, "skipped")
        self.assertIn("changed during validation", result.reason)
        self.assert_not_deleted(result, api)

    def test_open_pull_request_using_branch_prevents_deletion(self):
        open_pull = {
            "number": 34,
            "head": {
                "ref": "feature/task",
                "repo": {"full_name": REPOSITORY},
            },
        }
        result, api = self.run_cleanup(api=FakeAPI(open_pulls=[open_pull]))
        self.assertEqual(result.status, "skipped")
        self.assertIn("another open PR", result.reason)
        self.assert_not_deleted(result, api)

    def test_api_error_fails_closed(self):
        api = FakeAPI(failures={("GET", f"repos/{REPOSITORY}"): True})
        result, api = self.run_cleanup(api=api)
        self.assertEqual(result.status, "failed")
        self.assertIn("APIエラー", result.reason)
        self.assert_not_deleted(result, api)

    def test_api_error_while_checking_open_prs_fails_closed(self):
        api = FakeAPI(failures={("GET", f"repos/{REPOSITORY}/pulls"): True})
        result, api = self.run_cleanup(api=api)
        self.assertEqual(result.status, "failed")
        self.assert_not_deleted(result, api)

    def test_delete_api_error_is_reported_as_failure(self):
        delete_path = f"repos/{REPOSITORY}/git/refs/heads/feature/task"
        api = FakeAPI(failures={("DELETE", delete_path): True})
        result, api = self.run_cleanup(api=api)
        self.assertEqual(result.status, "failed")
        self.assertIn("削除API", result.reason)
        self.assertEqual(api.delete_calls, [])

    def test_job_summary_includes_skip_reason(self):
        result, _ = self.run_cleanup(event(merged=False))
        with tempfile.TemporaryDirectory() as temp_dir:
            summary_path = os.path.join(temp_dir, "summary.md")
            cleanup.report(result, summary_path)
            with open(summary_path, encoding="utf-8") as summary_file:
                content = summary_file.read()
            self.assertIn("skipped", content)
            self.assertIn("PR was not merged", content)

    def test_summary_escapes_untrusted_markup(self):
        self.assertIn("&lt;img", cleanup.markdown_cell("<img src=x>"))

    def test_dry_run_setting_fails_closed_for_invalid_values(self):
        self.assertTrue(cleanup.parse_dry_run("true"))
        self.assertFalse(cleanup.parse_dry_run("false"))
        with self.assertRaises(ValueError):
            cleanup.parse_dry_run("yes")

    def test_source_and_target_repository_must_match(self):
        result, api = self.run_cleanup(event(base_repo="example/other"))
        self.assertEqual(result.status, "skipped")
        self.assert_not_deleted(result, api)
        self.assertEqual(api.calls, [])

    def test_default_branch_change_during_validation_prevents_deletion(self):
        class ChangingDefaultAPI(FakeAPI):
            def __init__(self):
                super().__init__()
                self.repo_calls = 0

            def request(self, method, path, params=None):
                if method == "GET" and path == f"repos/{REPOSITORY}":
                    self.repo_calls += 1
                    if self.repo_calls == 2:
                        return {"default_branch": "feature/task"}
                return super().request(method, path, params)

        result, api = self.run_cleanup(api=ChangingDefaultAPI())
        self.assertEqual(result.status, "skipped")
        self.assertIn("default branch changed", result.reason)
        self.assert_not_deleted(result, api)


if __name__ == "__main__":
    unittest.main()
