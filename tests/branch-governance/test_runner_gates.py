"""Regression tests for runner eligibility, using the independently recorded matrix."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "branch-governance"))
from policy import Policy, Rule, INTEGRATION_BRANCHES, load_policy
from generate_runner_gates import (
    WORKFLOWS, generated_blocks, gate_sets, needs_assignment, needs_governance,
    render_assignment, render_cleanup, render_governance,
)
from test_check import EXPECTED, IDS, F, Y, U, O, OTHER


def evaluate_keys(gates, repo, branch, uid):
    defaults, allow, deny = gates
    key = f"{repo.lower()}:{branch}"
    actor_key = f"{key}:{uid}"
    return (key in defaults and actor_key not in deny) or actor_key in allow


class RunnerGateTests(unittest.TestCase):
    def test_review_and_assignment_gate_matrix(self):
        p = load_policy()
        for predicate in (needs_governance, needs_assignment):
            gates = gate_sets(p, predicate)
            for (repo, branch), (_, _, routes) in EXPECTED.items():
                for name, route in zip((F, Y, U, O, OTHER), routes):
                    with self.subTest(predicate=predicate.__name__, repo=repo, branch=branch, actor=name):
                        self.assertEqual(evaluate_keys(gates, "GOATech-JP/" + repo, branch, IDS[name]), bool(route))

    def test_unconfigured_and_optional_targets_do_not_start_review_jobs(self):
        p = load_policy()
        for predicate in (needs_governance, needs_assignment):
            gates = gate_sets(p, predicate)
            for repo, branch in (("GOATech-JP/unknown", "main"), ("GOATech-JP/GOATech", "develop"),
                                 ("GOATech-JP/Rendix", "feature/something"), ("GOATech-JP/Rendix", "change-requests")):
                self.assertFalse(evaluate_keys(gates, repo, branch, IDS[OTHER]))

    def test_author_specific_allow_can_be_generated(self):
        p = Policy({1: "author", 2: "reviewer"}, {("goatech-jp/test", "main"): Rule(route={"author": ("reviewer",)})})
        gates = gate_sets(p, needs_assignment)
        self.assertTrue(evaluate_keys(gates, "GOATech-JP/test", "main", 1))
        self.assertFalse(evaluate_keys(gates, "GOATech-JP/test", "main", 2))
        self.assertFalse(evaluate_keys(gates, "GOATech-JP/test", "main", 999))

    def test_committed_jobs_match_canonical_policy(self):
        for name, generated in generated_blocks(load_policy()).items():
            with self.subTest(workflow=name):
                content = (WORKFLOWS / name).read_text(encoding="utf-8")
                self.assertEqual(content.count(generated), 1)

    def test_sensitive_events_remain_eligible(self):
        gate = render_governance(load_policy())
        self.assertIn("github.event_name == 'push'", gate)
        self.assertIn("github.event_name == 'delete'", gate)
        self.assertIn("github.event_name == 'pull_request_review'", gate)
        self.assertIn("github.event.pull_request.merged == false", gate)
        self.assertNotIn("github.event.changes", gate, "PR title edits must not produce a skipped required check")
        self.assertIn("!github.event.pull_request.base.ref || !github.event.pull_request.user.id", gate)
        for branch in INTEGRATION_BRANCHES:
            self.assertIn(f'"{branch}"', gate)

    def test_assignment_retarget_and_cleanup_safety(self):
        assignment = render_assignment(load_policy())
        self.assertIn("github.event.changes.base", assignment)
        self.assertIn("github.event.pull_request.draft != true", assignment)
        cleanup = render_cleanup()
        self.assertIn("github.event.pull_request.merged == true", cleanup)
        self.assertIn("github.event.pull_request.head.repo.full_name == github.repository", cleanup)
        self.assertIn("!contains", cleanup)
        for branch in INTEGRATION_BRANCHES:
            self.assertIn(f'"{branch}"', cleanup)


if __name__ == "__main__":
    unittest.main()
