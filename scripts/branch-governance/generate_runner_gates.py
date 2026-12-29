#!/usr/bin/env python3
"""Generate Actions job-level conditions from the canonical policy.

Skip jobs before allocating a runner; the trusted Python checks remain the
authority whenever a job is needed. Do not hand-edit the generated blocks.
"""
import argparse
import json
import re
from pathlib import Path

from policy import INTEGRATION_BRANCHES, load_policy

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
START = "    # BEGIN GENERATED RUNNER GATE"
END = "    # END GENERATED RUNNER GATE"
PAIR = "format('{0}:{1}', github.repository, github.event.pull_request.base.ref)"
TRIPLE = "format('{0}:{1}:{2}', github.repository, github.event.pull_request.base.ref, github.event.pull_request.user.id)"


def needs_governance(rule, actor):
    reviewers, approvals, _ = rule.requirements(actor)
    return bool(reviewers or approvals)


def needs_assignment(rule, actor):
    return bool(rule.auto_reviewers(actor))


def gate_sets(policy, predicate):
    defaults, allow, deny = [], [], []
    for (repo, branch), rule in sorted(policy.rules.items()):
        key = f"{repo}:{branch}"
        default = predicate(rule, None)
        if default:
            defaults.append(key)
        for uid, actor in sorted(policy.ids.items()):
            actual = predicate(rule, actor)
            if actual != default:
                (allow if actual else deny).append(f"{key}:{uid}")
    return defaults, allow, deny


def contains(values, field):
    # The policy parser only allows safe repository/branch names and numeric IDs.
    if not values:
        return "false"
    return f"contains(fromJSON('{json.dumps(values, separators=(',', ':'))}'), {field})"


def eligibility(policy, predicate):
    defaults, allow, deny = gate_sets(policy, predicate)
    return (
        f"(({contains(defaults, PAIR)}\n"
        f"          && !{contains(deny, TRIPLE)})\n"
        f"          || {contains(allow, TRIPLE)})"
    )


def render_governance(policy):
    # A skipped job has a successful status. NEVER skip a required-review PR
    # merely because this is an edited/review-comment event. A new skipped
    # check on the same SHA could otherwise replace a failed required check.
    return f"""github.event_name == 'push'
        || (github.event_name == 'delete'
            && github.event.ref_type == 'branch'
            && {contains(sorted(INTEGRATION_BRANCHES), 'github.event.ref')})
        || ((github.event_name == 'pull_request' || github.event_name == 'pull_request_review')
            && !(github.event.action == 'closed' && github.event.pull_request.merged == false)
            && !(github.event.pull_request.draft == true && github.event.pull_request.merged != true)
            && (!github.event.pull_request.base.ref || !github.event.pull_request.user.id
                || {eligibility(policy, needs_governance)}))"""


def render_assignment(policy):
    # Retarget edits may change policy. Ordinary title/body edits need not
    # request reviewers again. If the changes payload is absent, run safely.
    return f"""github.event_name == 'pull_request_target'
        && contains(fromJSON('["opened","reopened","ready_for_review","edited"]'), github.event.action)
        && github.event.pull_request.state == 'open'
        && github.event.pull_request.draft != true
        && (github.event.action != 'edited' || !github.event.changes || github.event.changes.base)
        && (!github.event.pull_request.base.ref || !github.event.pull_request.user.id
            || {eligibility(policy, needs_assignment)})"""


def render_cleanup():
    return f"""github.event_name == 'pull_request_target'
        && github.event.action == 'closed'
        && github.event.pull_request.merged == true
        && github.event.pull_request.head.repo.full_name == github.repository
        && github.event.pull_request.head.ref
        && !{contains(sorted(INTEGRATION_BRANCHES), 'github.event.pull_request.head.ref')}"""


def block(expression):
    return START + "\n    if: >-\n      " + '$' + "{{\n        " + expression + "\n      }}\n" + END


def generated_blocks(policy):
    return {
        "reusable-branch-governance.yml": block(render_governance(policy)),
        "reusable-review-assignment.yml": block(render_assignment(policy)),
        "reusable-branch-cleanup.yml": block(render_cleanup()),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if committed gates differ")
    args = parser.parse_args()
    different = []
    for name, generated in generated_blocks(load_policy()).items():
        path = WORKFLOWS / name
        old = path.read_text(encoding="utf-8")
        pattern = rf"(?m)^{re.escape(START)}\n[\s\S]*?^{re.escape(END)}$"
        if len(re.findall(pattern, old)) != 1:
            raise SystemExit(f"Expected exactly one generated gate in {name}")
        new = re.sub(pattern, lambda _: generated, old)
        if new != old:
            different.append(name)
            if not args.check:
                path.write_text(new, encoding="utf-8")
    if args.check and different:
        raise SystemExit(f"Runner gates need regeneration: {', '.join(different)}")
    print("Runner gates are synchronized with policy.")


if __name__ == "__main__":
    main()
