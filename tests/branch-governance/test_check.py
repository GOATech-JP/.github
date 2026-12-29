"""Policy and governance tests: no production API calls."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "branch-governance"))
import check
import policy
import assign_reviewers

F, Y, U, O, OTHER = "ryu1998", "ririkayamada", "yusoueda", "minimori-marantaro", "other-user"
IDS = {F: 107539810, Y: 289941402, U: 115129263, O: 317769465, OTHER: 999}
SHA = "a" * 40
OLD = "b" * 40
EVENT = {"action": "opened", "pull_request": {"number": 7}}
# Independently recorded expectations for all 15 active branch combinations.
# direct users, exempt authors, routing for each of the four known accounts and other
EXPECTED = {
    (".github", "main"): ([F], [F], [(), (F,), (F,), (F,), (F,)]),
    ("GOATech", "main"): ([F], [F], [(), (F,), (F,), (F,), (F,)]),
    ("GOATech-web", "main"): ([], [], [(Y,), (F,), (F,Y), (F,Y), (F,Y)]),
    ("GOATech-web", "develop"): ([F,Y], [], [(), (), (), (), ()]),
    ("Rendix", "main"): ([], [], [(Y,), (F,), (F,), (F,), (F,)]),
    ("Rendix", "staging"): ([], [], [(Y,), (F,), (F,), (F,), (F,)]),
    ("Rendix", "develop"): ([F], [], [(), (), (), (), ()]),
    ("Rendix", "change-requests"): (["*"], [], [(), (), (), (), ()]),
    ("Rendix-sales", "main"): ([F,Y], [], [(Y,), (F,), (Y,), (Y,), (Y,)]),
    ("SiteStudio", "main"): ([], [F], [(), (F,), (F,), (F,), (F,)]),
    ("SiteStudio", "develop"): ([F], [F], [(), (F,), (F,), (F,), (F,)]),
    ("R3ude-web", "main"): ([], [], [(U,), (U,), (O,), (U,), (U,)]),
    ("R3ude-web", "develop"): ([U], [], [(), (), (), (), ()]),
    ("Dance", "main"): ([U], [U], [(U,), (U,), (), (U,), (U,)]),
    ("Dance-events", "main"): ([F,U], [F,U], [(), (U,), (), (U,), (U,)]),
}


def full(name):
    return "GOATech-JP/" + name


def user(name):
    return {"login": name, "id": IDS[name]}


def pr(base="main", author=OTHER, reviewers=(), **kw):
    return dict(base={"ref": base}, head={"sha": SHA}, user=user(author),
                requested_reviewers=[user(x) for x in reviewers], requested_teams=[],
                state="open", draft=False, **kw)


def review(name, state="APPROVED", sha=SHA):
    return {"user": user(name), "state": state, "commit_id": sha}


class FakeAPI:
    def __init__(self, detail=None, reviews=(), permissions=None, prs=None):
        self.detail = detail
        self.reviews = list(reviews)
        self.permissions = permissions or {}
        self.prs = prs or {}
        self.calls, self.write = [], []

    def get(self, path):
        self.calls.append(path)
        if path == "pulls/7":
            return self.detail
        if path.startswith("collaborators/"):
            name = path.split("/")[1]
            permission = self.permissions.get(name, "write")
            if permission == "missing":
                raise check.CheckError("404", 404)
            return {"permission": permission, "user": user(name)}
        raise AssertionError(path)

    def get_all(self, path):
        self.calls.append(path)
        if path == "pulls/7/reviews":
            return self.reviews
        return self.prs.get(path, [])

    def request_reviewers(self, number, reviewers):
        self.write.append((number, reviewers))


def violations(findings):
    return [x for x in findings if x.level == "violation"]


def push(branch, actor=OTHER, **kw):
    return dict(ref="refs/heads/"+branch, after=SHA,
                commits=[{"id": SHA}], forced=False, deleted=False,
                sender=user(actor)) | kw


class PolicyMatrixTests(unittest.TestCase):
    def test_all_15_rules_and_ids(self):
        p = policy.load_policy()
        self.assertEqual(len(p.rules), len(EXPECTED))
        self.assertEqual(p.ids, {IDS[x]: x for x in (F,Y,U,O)})
        for (repo, branch), (direct, exempt, routes) in EXPECTED.items():
            r = p.rule(full(repo), branch)
            with self.subTest(repo=repo, branch=branch):
                self.assertEqual(r.direct, tuple(direct))
                self.assertEqual(r.exempt, tuple(exempt))
                for name, route in zip((F,Y,U,O,OTHER), routes):
                    actor = p.actor(user(name))
                    self.assertEqual(r.auto_reviewers(actor), route)
                    count = len(route) if repo == "GOATech-web" and branch == "main" else int(bool(route))
                    expected_named = route if repo == "GOATech-web" and branch == "main" else ()
                    self.assertEqual(r.requirements(actor), (count,count,expected_named))

    def test_push_matrix(self):
        for (repo, branch), (direct, _, _) in EXPECTED.items():
            for name in IDS:
                with self.subTest(repo=repo, branch=branch, actor=name):
                    expected = "*" in direct or name in direct
                    actual = not violations(check.check_push(FakeAPI(), push(branch,name), full(repo)))
                    self.assertEqual(actual, expected)

    def test_review_matrix(self):
        for (repo, branch), (_, _, routes) in EXPECTED.items():
            for name, target in zip((F,Y,U,O,OTHER), routes):
                with self.subTest(repo=repo, branch=branch, author=name):
                    bad = check.check_pull_request(FakeAPI(pr(branch,name)),EVENT,full(repo))
                    self.assertEqual(bool(violations(bad)), bool(target))
                    good = check.check_pull_request(FakeAPI(pr(branch,name), [review(x) for x in target]),EVENT,full(repo))
                    self.assertFalse(violations(good))

    def test_unused_branch_is_protected_and_no_direct_push(self):
        self.assertTrue(violations(check.check_push(FakeAPI(),push("develop",F),full("GOATech"))))
        self.assertFalse(violations(check.check_pull_request(FakeAPI(pr("develop")),EVENT,full("GOATech"))))

    def test_case_insensitive_and_stable_id(self):
        p = policy.load_policy()
        self.assertTrue(p.direct_allowed("goatech-jp/dance","main",{"id":IDS[U],"login":"changed-login"}))
        self.assertFalse(p.direct_allowed(full("Dance"),"main",{"id":IDS[F],"login":U}))
        self.assertFalse(p.direct_allowed(full("Dance"),"main",{"login":U}))
        self.assertFalse(p.direct_allowed(full("Dance"),"main",{"id":True}))

    def test_invalid_policy_fails_closed(self):
        for content in ("version 1\n", "version 2\nuser x 1\nrule GOATech-JP/a main x 1 1 - *=x any\n"):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/"p.txt"
                path.write_text(content)
                with self.assertRaises(policy.PolicyError):
                    policy.load_policy(path)


class ReviewTests(unittest.TestCase):
    def check(self, detail, reviews=(), repo=".github", permissions=None):
        return check.check_pull_request(FakeAPI(detail,reviews,permissions),EVENT,full(repo))

    def test_requested_without_approval_fails(self):
        v = violations(self.check(pr(reviewers=[F])))
        self.assertEqual([x.operation for x in v], ["レビュー承認不足"])

    def test_history_substitutes_requested(self):
        self.assertFalse(violations(self.check(pr(),[review(F)])))

    def test_self_and_pending_dont_count(self):
        for bad in ([review(OTHER)], [review(F,"PENDING")]):
            self.assertTrue(violations(self.check(pr(),bad)))

    def test_stale_review_does_not_count(self):
        self.assertTrue(violations(self.check(pr(),[review(F,sha=OLD)])))

    def test_read_and_missing_permissions_do_not_count(self):
        for permission in ("read","none","missing"):
            self.assertTrue(violations(self.check(pr(),[review(F)],permissions={F:permission})))

    def test_latest_substantive_state(self):
        self.assertFalse(violations(self.check(pr(),[review(F),review(F,"COMMENTED")])))
        for state in ("DISMISSED","CHANGES_REQUESTED"):
            self.assertTrue(violations(self.check(pr(),[review(F),review(F,state)])))

    def test_blocking_change_request(self):
        self.assertTrue(violations(self.check(pr(),[review(F),review(Y,"CHANGES_REQUESTED")])))

    def test_web_two_exact_reviewers(self):
        for reviews in ([review(F)], [review(F),review(U)], [review(F),review(Y,sha=OLD)]):
            self.assertTrue(violations(self.check(pr(),reviews,"GOATech-web")))
        self.assertFalse(violations(self.check(pr(),[review(F),review(Y)],"GOATech-web")))

    def test_web_one_when_fujishiro_author(self):
        self.assertFalse(violations(self.check(pr(author=F),[review(Y)],"GOATech-web")))
        self.assertTrue(violations(self.check(pr(author=F),[review(U)],"GOATech-web")))

    def test_draft_and_unmerged_close_ignored(self):
        for change in ({"draft":True},{"state":"closed","merged":False}):
            self.assertFalse(violations(self.check(pr()|change)))

    def test_merged_pr_audited(self):
        detail=pr()|{"state":"closed","merged":True}
        self.assertTrue(violations(self.check(detail)))

    def test_feature_target_ignored(self):
        self.assertFalse(violations(self.check(pr("feature/x"))))

    def test_unidentified_author_fails(self):
        with self.assertRaises(check.CheckError):
            self.check(pr()|{"user":{"login":F}})

    def test_review_event_dispatch(self):
        with patch.dict(os.environ,{"GITHUB_REPOSITORY":full(".github")}):
            self.assertFalse(violations(check.run_checks("pull_request_review",EVENT,FakeAPI(pr(),[review(F)]))))


class PushTests(unittest.TestCase):
    def test_all_integration_force_push_rejected_even_allowlisted(self):
        for branch in policy.INTEGRATION_BRANCHES:
            self.assertTrue(violations(check.check_push(FakeAPI(),push(branch,F,forced=True),full("Rendix"))))

    def test_missing_flags_fail_closed(self):
        for name in ("forced","deleted"):
            e=push("main",F); del e[name]
            with self.assertRaises(check.CheckError):
                check.check_push(FakeAPI(),e,full(".github"))

    def test_all_integration_deletions_rejected(self):
        for branch in policy.INTEGRATION_BRANCHES:
            self.assertTrue(violations(check.check_delete({"ref_type":"branch","ref":branch})))

    def test_deleted_push_handled_separately(self):
        self.assertEqual(check.check_push(FakeAPI(),push("main",F,deleted=True),full(".github")),[])

    def test_feature_and_tag_ignored(self):
        self.assertFalse(check.check_push(FakeAPI(),push("feature/x"),full("Rendix")))
        self.assertFalse(check.check_delete({"ref_type":"tag","ref":"main"}))

    def test_pr_merge_detected(self):
        summary={"merged_at":"now","base":{"ref":"main"}}
        api=FakeAPI(prs={f"commits/{SHA}/pulls":[summary]})
        self.assertFalse(violations(check.check_push(api,push("main",OTHER),full("Rendix"))))

    def test_wrong_target_or_unmerged_fails(self):
        for summary in ({"merged_at":None,"base":{"ref":"main"}},{"merged_at":"now","base":{"ref":"develop"}}):
            api=FakeAPI(prs={f"commits/{SHA}/pulls":[summary]})
            self.assertTrue(violations(check.check_push(api,push("main",OTHER),full("Rendix"))))

    def test_mixed_commits_not_authorized(self):
        summary={"merged_at":"now","base":{"ref":"main"}}
        api=FakeAPI(prs={f"commits/{OLD}/pulls":[summary]})
        self.assertTrue(violations(check.check_push(api,push("main",OTHER,commits=[{"id":OLD},{"id":SHA}]),full("Rendix"))))

    def test_shared_sha_in_exact_target_merge_pr(self):
        earlier = {"number": 362, "merged_at": "now", "base": {"ref": "main"}}
        target = {"number": 363, "merged_at": "now", "base": {"ref": "staging"},
                  "merge_commit_sha": SHA}
        api = FakeAPI(prs={f"commits/{OLD}/pulls": [earlier],
                           f"commits/{SHA}/pulls": [target],
                           "pulls/363/commits": [{"sha": OLD}]})
        event = push("staging", OTHER, commits=[{"id": OLD}, {"id": SHA}])
        self.assertFalse(violations(check.check_push(api, event, full("Rendix"))))
        self.assertIn("pulls/363/commits", api.calls)

    def test_shared_sha_fallback_rejects_unrelated_commit(self):
        extra = "c" * 40
        target = {"number": 363, "merged_at": "now", "base": {"ref": "staging"},
                  "merge_commit_sha": SHA}
        api = FakeAPI(prs={f"commits/{SHA}/pulls": [target],
                           "pulls/363/commits": [{"sha": OLD}]})
        event = push("staging", OTHER, commits=[{"id": OLD}, {"id": extra}, {"id": SHA}])
        result = violations(check.check_push(api, event, full("Rendix")))
        self.assertEqual(len(result), 1)
        self.assertIn(extra[:7], result[0].message)
        self.assertNotIn(OLD[:7], result[0].message)

    def test_shared_sha_fallback_requires_exact_target_merged_commit(self):
        target = {"number": 363, "merged_at": "now", "base": {"ref": "staging"},
                  "merge_commit_sha": SHA}
        for summary in (target | {"base": {"ref": "main"}},
                        target | {"merged_at": None},
                        target | {"merge_commit_sha": "c" * 40},
                        target | {"number": None}):
            with self.subTest(summary=summary):
                api = FakeAPI(prs={f"commits/{SHA}/pulls": [summary],
                                   "pulls/363/commits": [{"sha": OLD}]})
                event = push("staging", OTHER, commits=[{"id": OLD}, {"id": SHA}])
                self.assertTrue(violations(check.check_push(api, event, full("Rendix"))))
                self.assertNotIn("pulls/363/commits", api.calls)

    def test_no_extra_calls_when_all_commits_already_associated(self):
        target = {"number": 363, "merged_at": "now", "base": {"ref": "staging"},
                  "merge_commit_sha": SHA}
        api = FakeAPI(prs={f"commits/{SHA}/pulls": [target],
                           f"commits/{OLD}/pulls": [target]})
        event = push("staging", OTHER, commits=[{"id": OLD}, {"id": SHA}])
        self.assertFalse(violations(check.check_push(api, event, full("Rendix"))))
        self.assertEqual(api.calls, [f"commits/{OLD}/pulls", f"commits/{SHA}/pulls"])

    def test_truncated_marks_uncertainty(self):
        summary={"merged_at":"now","base":{"ref":"main"}}
        api=FakeAPI(prs={f"commits/{SHA}/pulls":[summary]})
        result=check.check_push(api,push("main",OTHER,commits=[{"id":SHA}]*20),full("Rendix"))
        self.assertEqual(result[0].level,"warning")

    def test_commit_author_does_not_replace_sender(self):
        e=push("main",OTHER,commits=[{"id":SHA,"author":user(F)}])
        self.assertTrue(violations(check.check_push(FakeAPI(),e,full(".github"))))


class AssignmentTests(unittest.TestCase):
    def test_routes(self):
        for (repo,branch),(_,_,routes) in EXPECTED.items():
            for actor, target in zip((F,Y,U,O,OTHER),routes):
                with self.subTest(repo=repo,branch=branch,actor=actor):
                    api=FakeAPI(pr(branch,actor))
                    status,actual=assign_reviewers.assign(api,EVENT,full(repo))
                    self.assertEqual(actual,list(target))
                    self.assertEqual(api.write,[(7,list(target))] if target else [])

    def test_keeps_manual_and_requests_only_missing(self):
        api=FakeAPI(pr(reviewers=[F,O]))
        self.assertEqual(assign_reviewers.assign(api,EVENT,full("GOATech-web")),("requested",[Y]))
        self.assertEqual(api.write,[(7,[Y])])

    def test_history_not_re_requested(self):
        api=FakeAPI(pr(),[review(F,"COMMENTED")])
        self.assertEqual(assign_reviewers.assign(api,EVENT,full(".github"))[1],[])
        self.assertEqual(api.write,[])

    def test_skip_on_draft_closed_unrelated_event(self):
        for event,detail in ((EVENT,pr()|{"draft":True}),(EVENT,pr()|{"state":"closed"}),({"action":"synchronize"},pr())):
            api=FakeAPI(detail)
            assign_reviewers.assign(api,event,full(".github"))
            self.assertFalse(api.write)

    def test_read_permission_fails_without_write(self):
        api=FakeAPI(pr(),permissions={F:"read"})
        with self.assertRaises(check.CheckError):
            assign_reviewers.assign(api,EVENT,full(".github"))
        self.assertFalse(api.write)

    def test_retargeted_pr_skips_write(self):
        class ChangingAPI(FakeAPI):
            def get(self,path):
                if path=="pulls/7" and self.calls.count(path):
                    return pr("develop")
                return super().get(path)
        api=ChangingAPI(pr())
        self.assertEqual(assign_reviewers.assign(api,EVENT,full(".github"))[1],[])
        self.assertFalse(api.write)

    def test_annotation_escaping(self):
        self.assertEqual(check.escape_annotation("a%b\nc\rd"),"a%25b%0Ac%0Dd")


if __name__ == "__main__":
    unittest.main()
