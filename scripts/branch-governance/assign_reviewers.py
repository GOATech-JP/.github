#!/usr/bin/env python3
"""Request missing policy reviewers using only trusted code and PR metadata.

Never executes PR code; never changes branches, merges or posts approvals.
"""
import json
import os
import sys

from check import CheckError, GitHubAPI, escape_annotation, fetch_pr, has_write_access, read_review_state
from policy import PolicyError, load_policy


class ReviewAPI(GitHubAPI):
    def request_reviewers(self, number, reviewers):
        self._request(f"pulls/{number}/requested_reviewers", method="POST", payload={"reviewers": reviewers})


def assign(api, event, repository, policy=None):
    policy = policy or load_policy()
    if event.get("action") not in {"opened", "reopened", "ready_for_review", "edited"}:
        return "skipped", []
    number, pr = fetch_pr(api, event)
    if pr.get("state") != "open" or pr.get("draft") is not False:
        return "skipped", []
    base = pr["base"].get("ref", "")
    # Author ID is authoritative, not arbitrary commit author names.
    if type((pr.get("user") or {}).get("id")) is not int:
        raise CheckError("PR作成者のIDを取得できません")
    targets = policy.rule(repository, base).auto_reviewers(policy.actor(pr["user"]))
    if not targets:
        return "skipped", []
    requested, history, _ = read_review_state(pr, api.get_all(f"pulls/{number}/reviews"))
    # Never remove manual requests or re-request someone with review history.
    remaining = [name for name in targets if name not in requested and name not in history]
    if not remaining:
        return "already assigned or reviewed", []
    # Fail closed if a routed reviewer has lost write permissions or changed identity.
    ids = {name: uid for uid, name in policy.ids.items()}
    for name in remaining:
        if not has_write_access(api, name, {"id": ids[name], "login": name}):
            raise CheckError(f"指定先のアカウントまたはWrite権限を確認できません: {name}")
    # Re-read latest PR to avoid acting on a closed/retargeted PR.
    _, latest = fetch_pr(api, event)
    if (latest.get("state") != "open" or latest.get("draft") is not False
            or latest["base"].get("ref") != base
            or (latest.get("user") or {}).get("id") != pr["user"]["id"]):
        return "skipped (PR changed)", []
    requested, history, _ = read_review_state(latest, api.get_all(f"pulls/{number}/reviews"))
    remaining = [name for name in remaining if name not in requested and name not in history]
    if remaining:
        api.request_reviewers(number, remaining)
        return "requested", remaining
    return "already assigned or reviewed", []


def main():
    try:
        if os.environ.get("GITHUB_EVENT_NAME") != "pull_request_target":
            raise CheckError("信頼済み pull_request_target イベントのみ許可します")
        repo = os.environ["GITHUB_REPOSITORY"]
        token = os.environ["GITHUB_TOKEN"]
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as fh:
            event = json.load(fh)
        api = ReviewAPI(os.environ.get("GITHUB_API_URL", "https://api.github.com"), repo, token)
        status, users = assign(api, event, repo)
        message = f"Reviewer assignment: {status}" + (f" ({', '.join(users)})" if users else "")
        print(message)
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
                fh.write(f"## Reviewer assignment\n\n{message}\n")
        return 0
    except (CheckError, PolicyError, KeyError, OSError, ValueError) as exc:
        print(f"::error title=Reviewer assignment::{escape_annotation(str(exc))}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
