"""check.py の判定ロジックのユニットテスト（GitHub API はフェイクで置き換える）。

実行: python -m unittest discover -s tests/branch-governance -v
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts", "branch-governance"))

import check  # noqa: E402


class FakeAPI:
    """path（repos/ 以下の相対パス）をキーに、事前定義されたレスポンスを返す。"""

    def __init__(self, responses=None, lists=None):
        self.responses = responses or {}
        self.lists = lists or {}
        self.calls = []

    def get(self, path):
        self.calls.append(path)
        return self.responses[path]

    def get_all(self, path):
        self.calls.append(path)
        return self.lists.get(path, [])


def pr_payload(number=1, base="develop", action="opened"):
    return {"action": action, "pull_request": {"number": number, "base": {"ref": base}}}


def pr_detail(base="develop", author="alice", requested=(), teams=()):
    return {
        "base": {"ref": base},
        "user": {"login": author},
        "requested_reviewers": [{"login": u} for u in requested],
        "requested_teams": [{"slug": t} for t in teams],
    }


def review(user, state="APPROVED"):
    return {"user": {"login": user}, "state": state}


def push_event(branch, after="a" * 40, commits=None, forced=False, deleted=False):
    return {
        "ref": f"refs/heads/{branch}",
        "after": after,
        "commits": commits if commits is not None else [{"id": after}],
        "forced": forced,
        "deleted": deleted,
    }


def pr_list(base, merged=True):
    return [{"base": {"ref": base}, "merged_at": "2026-12-01T00:00:00Z" if merged else None}]


def levels(findings):
    return [f.level for f in findings]


class PullRequestReviewerTests(unittest.TestCase):
    def run_pr(self, detail, reviews=(), action="opened", base="develop"):
        number = 7
        api = FakeAPI(
            responses={f"pulls/{number}": detail},
            lists={f"pulls/{number}/reviews": list(reviews)},
        )
        return check.check_pull_request(api, pr_payload(number, base, action))

    def test_feature_base_is_out_of_scope(self):
        findings = self.run_pr(pr_detail(base="feature/x"), base="feature/x")
        self.assertEqual(levels(findings), ["notice"])
        self.assertIn("対象外", findings[0].message)

    def test_no_reviewers_no_reviews_is_violation(self):  # 検証 No.10
        findings = self.run_pr(pr_detail())
        self.assertEqual(levels(findings), ["violation"])
        self.assertEqual(findings[0].operation, "PR作成・更新時のレビュアー未指定")

    def test_one_requested_reviewer_passes(self):  # 検証 No.11
        findings = self.run_pr(pr_detail(requested=["bob"]))
        self.assertEqual(levels(findings), ["notice"])

    def test_requested_team_passes(self):
        findings = self.run_pr(pr_detail(teams=["core"]))
        self.assertEqual(levels(findings), ["notice"])

    def test_author_in_requested_reviewers_is_ignored(self):
        findings = self.run_pr(pr_detail(author="alice", requested=["alice"]))
        self.assertEqual(levels(findings), ["violation"])

    def test_reviewed_but_no_longer_requested_passes(self):  # 検証 No.13
        findings = self.run_pr(pr_detail(requested=[]), reviews=[review("bob")])
        self.assertEqual(levels(findings), ["notice"])

    def test_all_reviewers_removed_without_review_is_violation(self):  # 検証 No.12
        findings = self.run_pr(pr_detail(requested=[]), action="review_request_removed")
        self.assertEqual(levels(findings), ["violation"])
        self.assertEqual(findings[0].operation, "レビュアー指定解除後の未指定")

    def test_author_review_does_not_count(self):
        findings = self.run_pr(pr_detail(author="alice"), reviews=[review("alice")])
        self.assertEqual(levels(findings), ["violation"])

    def test_pending_review_does_not_count(self):
        findings = self.run_pr(pr_detail(), reviews=[review("bob", state="PENDING")])
        self.assertEqual(levels(findings), ["violation"])

    def test_staging_and_main_also_require_reviewer(self):
        for base in ("docs/change-requests", "staging", "main"):
            findings = self.run_pr(pr_detail(base=base), base=base)
            self.assertEqual(levels(findings), ["violation"], base)

    def test_closed_action_is_skipped_by_dispatcher(self):
        api = FakeAPI()
        event = pr_payload(action="closed")
        self.assertEqual(check.run_checks("pull_request", event, api), [])
        self.assertEqual(api.calls, [])


class PushTests(unittest.TestCase):
    def test_feature_push_is_out_of_scope(self):  # 検証 No.4 相当（判定対象外）
        api = FakeAPI()
        findings = check.check_push(api, push_event("feature/x"))
        self.assertEqual(findings, [])
        self.assertEqual(api.calls, [])

    def test_develop_normal_push_is_allowed(self):  # 検証 No.1
        api = FakeAPI()
        findings = check.check_push(api, push_event("develop"))
        self.assertEqual(levels(findings), ["notice"])
        self.assertEqual(api.calls, [])  # develop は直接Push可のためAPIを呼ばない

    def test_develop_force_push_is_violation(self):  # 検証 No.9
        findings = check.check_push(FakeAPI(), push_event("develop", forced=True))
        self.assertEqual(levels(findings), ["violation"])
        self.assertEqual(findings[0].operation, "Force Push")

    def test_staging_force_push_reports_force_and_direct_when_no_pr(self):
        sha = "a" * 40
        api = FakeAPI(lists={f"commits/{sha}/pulls": []})
        findings = check.check_push(api, push_event("staging", after=sha, forced=True))
        self.assertEqual([f.operation for f in findings], ["Force Push", "直接Push"])

    def test_direct_push_to_staging_is_violation(self):  # 検証 No.2
        sha = "b" * 40
        api = FakeAPI(lists={f"commits/{sha}/pulls": []})
        findings = check.check_push(api, push_event("staging", after=sha, commits=[{"id": sha}]))
        self.assertEqual(levels(findings), ["violation"])
        self.assertEqual(findings[0].operation, "直接Push")

    def test_direct_push_to_main_is_violation(self):  # 検証 No.3
        sha = "c" * 40
        api = FakeAPI(lists={f"commits/{sha}/pulls": pr_list("develop")})  # 別ブランチ宛てのPRは対象外
        findings = check.check_push(api, push_event("main", after=sha, commits=[{"id": sha}]))
        self.assertEqual(levels(findings), ["violation"])

    def test_merge_commit_via_pr_is_allowed(self):  # 検証 No.14（Merge Commit）
        merge = "d" * 40
        feature = "e" * 40
        api = FakeAPI(
            lists={
                f"commits/{merge}/pulls": pr_list("main"),
                f"commits/{feature}/pulls": pr_list("main"),
            }
        )
        event = push_event("main", after=merge, commits=[{"id": feature}, {"id": merge}])
        findings = check.check_push(api, event)
        self.assertEqual(levels(findings), ["notice"])

    def test_squash_merge_via_pr_is_allowed(self):  # 検証 No.14（Squash）
        squash = "f" * 40
        api = FakeAPI(lists={f"commits/{squash}/pulls": pr_list("staging")})
        findings = check.check_push(api, push_event("staging", after=squash, commits=[{"id": squash}]))
        self.assertEqual(levels(findings), ["notice"])

    def test_mixed_association_is_uncertain_warning(self):
        a, b = "1" * 40, "2" * 40
        api = FakeAPI(
            lists={
                f"commits/{a}/pulls": pr_list("staging"),
                f"commits/{b}/pulls": [],
            }
        )
        findings = check.check_push(api, push_event("staging", after=b, commits=[{"id": a}, {"id": b}]))
        self.assertEqual(levels(findings), ["warning"])

    def test_pr_not_merged_does_not_count(self):
        sha = "3" * 40
        api = FakeAPI(lists={f"commits/{sha}/pulls": pr_list("staging", merged=False)})
        findings = check.check_push(api, push_event("staging", after=sha, commits=[{"id": sha}]))
        self.assertEqual(levels(findings), ["violation"])

    def test_truncated_commit_list_checks_only_after(self):
        after = "4" * 40
        commits = [{"id": str(i) * 40} for i in range(check.PUSH_COMMITS_PAYLOAD_LIMIT)]
        api = FakeAPI(lists={f"commits/{after}/pulls": pr_list("main")})
        event = push_event("main", after=after, commits=commits)
        findings = check.check_push(api, event)
        self.assertEqual(api.calls, [f"commits/{after}/pulls"])
        self.assertEqual(levels(findings), ["notice"])

    def test_deleted_push_is_left_to_delete_event(self):  # 二重報告を避ける
        api = FakeAPI()
        self.assertEqual(check.check_push(api, push_event("main", deleted=True)), [])
        self.assertEqual(api.calls, [])

    def test_tag_push_is_ignored(self):
        event = {"ref": "refs/tags/v1.0.0", "after": "5" * 40, "commits": [], "forced": False}
        self.assertEqual(check.check_push(FakeAPI(), event), [])


class DeleteTests(unittest.TestCase):
    def test_integration_branch_deletion_is_violation(self):  # 検証 No.5〜7
        for branch in ("develop", "docs/change-requests", "staging", "main"):
            findings = check.check_delete({"ref_type": "branch", "ref": branch})
            self.assertEqual(levels(findings), ["violation"], branch)

    def test_feature_deletion_is_allowed(self):  # 検証 No.8
        self.assertEqual(check.check_delete({"ref_type": "branch", "ref": "feature/x"}), [])

    def test_tag_deletion_is_ignored(self):
        self.assertEqual(check.check_delete({"ref_type": "tag", "ref": "main"}), [])


class ReportingTests(unittest.TestCase):
    def test_annotation_escaping(self):
        self.assertEqual(check.escape_annotation("a%b\nc\rd"), "a%25b%0Ac%0Dd")


if __name__ == "__main__":
    unittest.main()
