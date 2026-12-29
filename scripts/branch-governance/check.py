#!/usr/bin/env python3
"""Read-only repository-specific push and PR review checks."""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import html
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from policy import INTEGRATION_BRANCHES, PolicyError, load_policy

PUSH_COMMITS_PAYLOAD_LIMIT = 20
API_VERSION = "2022-11-28"
MAX_PAGES = 50


class CheckError(Exception):
    """判定不能。APIやポリシーの異常時は成功扱いにしない。"""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


@dataclass
class Finding:
    level: str  # "violation" | "warning" | "notice"
    branch: str
    operation: str
    message: str


class GitHubAPI:
    """GitHub REST API の最小クライアント（GITHUB_TOKEN で読み取りのみ行う）。"""

    def __init__(self, base_url: str, repository: str, token: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.repository = repository
        self.token = token

    def _request(self, path: str, params: Optional[Dict[str, Any]] = None, *, method="GET", payload=None) -> Any:
        url = f"{self.base_url}/repos/{self.repository}/{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(
            url,
            method=method,
            data=json.dumps(payload).encode("utf-8") if payload is not None else None,
            headers={
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": API_VERSION,
                "User-Agent": "branch-governance-check",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read()
                return json.loads(body.decode("utf-8")) if body else None
        except urllib.error.HTTPError as exc:
            raise CheckError(f"GitHub API が HTTP {exc.code} を返しました: {path}", exc.code) from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise CheckError(f"GitHub API への接続または応答の解析に失敗しました: {path}") from exc

    def get(self, path: str) -> Any:
        return self._request(path)

    def get_all(self, path: str) -> List[Any]:
        """per_page=100 で全ページを取得する。"""
        items: List[Any] = []
        for page in range(1, MAX_PAGES + 1):
            batch = self._request(path, {"per_page": 100, "page": page})
            if not isinstance(batch, list):
                raise CheckError(f"API リストの形式が不正です: {path}")
            items.extend(batch)
            if len(batch) < 100:
                return items
        raise CheckError(f"ページ数が上限を超えました: {path}")


def login(user):
    value = user.get("login") if isinstance(user, dict) else None
    return value.lower() if isinstance(value, str) else ""


def same_user(left, right):
    if isinstance(left, dict) and isinstance(right, dict):
        if type(left.get("id")) is int and type(right.get("id")) is int:
            return left["id"] == right["id"]
    return bool(login(left)) and login(left) == login(right)


def read_review_state(pr, reviews):
    """Return individual reviewer requests/history and latest substantive review per user.

    A COMMENTED review counts as participation, but does not undo an APPROVED
    or CHANGES_REQUESTED state. API review list is chronological.
    """
    author = pr.get("user") or {}
    requested = {
        login(u) for u in pr.get("requested_reviewers", [])
        if login(u) and not same_user(u, author)
    }
    history, latest = set(), {}
    for review in reviews:
        if not isinstance(review, dict):
            raise CheckError("レビュー履歴の形式が不正です")
        user = review.get("user")
        name = login(user)
        state = review.get("state")
        if not name or same_user(user, author) or state == "PENDING":
            continue
        if state in {"APPROVED", "CHANGES_REQUESTED", "COMMENTED"}:
            history.add(name)
        if state in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
            latest[name] = review
    return requested, history, latest


def has_write_access(api, username, user=None):
    encoded = urllib.parse.quote(username, safe="")
    try:
        result = api.get(f"collaborators/{encoded}/permission")
    except CheckError as exc:
        if exc.status == 404:
            return False
        raise
    if not isinstance(result, dict):
        raise CheckError("レビュアー権限の取得に失敗しました")
    # Verify the API identity too when known, to avoid granting credit to a recycled login.
    identity = result.get("user")
    if user is not None and (not isinstance(identity, dict) or not same_user(identity, user)):
        return False
    return result.get("permission") in {"write", "maintain", "admin"}


def fetch_pr(api, event):
    number = (event.get("pull_request") or {}).get("number")
    if type(number) is not int or number < 1:
        raise CheckError("PR番号を取得できません")
    pr = api.get(f"pulls/{number}")
    if not isinstance(pr, dict) or not isinstance(pr.get("base"), dict):
        raise CheckError("PRメタデータが不正です")
    return number, pr


def check_pull_request(api, event, repository=None, policy=None):
    repository = repository or os.environ.get("GITHUB_REPOSITORY", "")
    policy = policy or load_policy()
    number, pr = fetch_pr(api, event)
    base = pr["base"].get("ref", "")
    if base not in INTEGRATION_BRANCHES:
        return [Finding("notice", base, "PR判定", f"PR #{number}: 対象外")]
    if pr.get("state") == "closed" and pr.get("merged") is not True:
        return [Finding("notice", base, "PR判定", f"PR #{number}: 未マージClose")]
    if pr.get("draft") is True and pr.get("merged") is not True:
        return [Finding("notice", base, "PR判定", f"PR #{number}: Draft（Ready時に再判定）")]
    if not isinstance(pr.get("user"), dict) or type(pr["user"].get("id")) is not int:
        raise CheckError("PR作成者のIDが取得できません")
    rule = policy.rule(repository, base)
    actor = policy.actor(pr["user"])
    review_count, approval_count, named = rule.requirements(actor)
    if not review_count and not approval_count:
        return [Finding("notice", base, "PR判定", f"PR #{number}: レビュアー指定・承認は任意")]

    reviews = api.get_all(f"pulls/{number}/reviews")
    requested, history, latest = read_review_state(pr, reviews)
    participants = requested | history
    findings = []
    if len(participants) < review_count or not set(named).issubset(participants):
        findings.append(Finding(
            "violation", base, "レビュアー指定不足",
            f"PR #{number}: 個人レビュアー {len(participants)}/{review_count} 名。"
            + (f"指定すべきレビュアー: {', '.join(named)}。" if named else "")
        ))

    if approval_count:
        head_sha = (pr.get("head") or {}).get("sha")
        if not isinstance(head_sha, str) or not head_sha:
            raise CheckError("PRのhead SHAが取得できません")
        approved, blocked = set(), set()
        for name, review in latest.items():
            state = review.get("state")
            if state not in {"APPROVED", "CHANGES_REQUESTED"}:
                continue
            if state == "APPROVED" and review.get("commit_id") != head_sha:
                continue
            if not has_write_access(api, name, review.get("user")):
                continue
            if state == "APPROVED":
                # For explicitly named approvers ensure stable IDs match the policy.
                if name in named and policy.actor(review.get("user")) != name:
                    continue
                approved.add(name)
            else:
                blocked.add(name)
        if len(approved) < approval_count or not set(named).issubset(approved) or blocked:
            findings.append(Finding(
                "violation", base, "レビュー承認不足",
                f"PR #{number}: 最新headに対する有効な承認 {len(approved)}/{approval_count} 名。"
                + (f"必要な承認者: {', '.join(named)}。" if named else "")
                + (f"変更要求中: {', '.join(sorted(blocked))}。" if blocked else "")
            ))

    if not findings:
        findings.append(Finding("notice", base, "PR判定", f"PR #{number}: レビュアー指定・承認の条件を満たしています"))
    return findings


def classify_push_commits(api, event, branch, repository, policy=None):
    """Distinguish known PR-associated commits from suspected direct pushes.

    Commit/PR association is an audit heuristic, not a server-side push guard.
    Mixed or unassociated commits from disallowed users fail the check.
    """
    policy = policy or load_policy()
    sender = event.get("sender")
    if (event.get("forced") is False and event.get("deleted") is False
            and policy.direct_allowed(repository, branch, sender)):
        return Finding("notice", branch, "直接Push許可", "ポリシーで許可された通常Pushです")
    after = event.get("after")
    if not isinstance(after, str) or not after:
        raise CheckError("Push後のSHAが取得できません")
    commits = event.get("commits", [])
    commit_ids = [c["id"] for c in commits if isinstance(c, dict) and c.get("id")]
    truncated = len(commits) >= PUSH_COMMITS_PAYLOAD_LIMIT
    if truncated:
        commit_ids = [after]
    elif after not in commit_ids:
        commit_ids.append(after)

    not_via_pr = []
    verified_merge_prs = set()
    for sha in commit_ids:
        prs = api.get_all(f"commits/{sha}/pulls")
        merged_to_branch = [
            pr for pr in prs
            if pr.get("merged_at") and (pr.get("base") or {}).get("ref") == branch
        ]
        if not merged_to_branch:
            not_via_pr.append(sha)
        for pr in merged_to_branch:
            number = pr.get("number")
            if pr.get("merge_commit_sha") == sha and type(number) is int and number > 0:
                verified_merge_prs.add(number)

    # A commit reused in PRs to multiple branches can be associated only with
    # the first merged PR by GitHub's commit-to-PR endpoint. Use the exact
    # merge commit in this push as evidence, then check explicit PR membership.
    # Never excuse an unrelated commit or a PR to a different branch.
    if not_via_pr and verified_merge_prs:
        included = set()
        for number in sorted(verified_merge_prs):
            included.update(
                c["sha"] for c in api.get_all(f"pulls/{number}/commits")
                if isinstance(c, dict) and isinstance(c.get("sha"), str)
            )
        not_via_pr = [sha for sha in not_via_pr if sha not in included]
    if not_via_pr:
        return Finding("violation", branch, "直接Push",
                       "許可された直接Pushまたはマージ済みPRと確認できないコミットがあります: "
                       + ", ".join(s[:7] for s in not_via_pr))
    if truncated:
        return Finding("warning", branch, "Push判定",
                       "コミット一覧の上限により末尾のみPRとの関連を確認しました。完全な証明ではありません。")
    return None


def check_push(api, event, repository=None):
    ref = event.get("ref", "")
    if not ref.startswith("refs/heads/"):
        return []
    branch = ref[len("refs/heads/"):]
    if branch not in INTEGRATION_BRANCHES or event.get("deleted"):
        return []
    if event.get("forced"):
        return [Finding("violation", branch, "Force Push", "統合ブランチへのForce Pushは禁止です")]
    if event.get("forced") is not False or event.get("deleted") is not False:
        raise CheckError("Push種別を確認できません")
    finding = classify_push_commits(api, event, branch, repository or os.environ.get("GITHUB_REPOSITORY", ""))
    return [finding or Finding("notice", branch, "Push判定", "マージ済みPRに関連したPushです")]


def check_delete(event: Dict[str, Any]) -> List[Finding]:
    if event.get("ref_type") != "branch":
        return []
    branch = event.get("ref", "")
    if branch not in INTEGRATION_BRANCHES:
        return []
    return [Finding("violation", branch, "ブランチ削除", "統合ブランチが削除されました。")]


def run_checks(event_name, event, api):
    if event_name in {"pull_request", "pull_request_review"}:
        return check_pull_request(api, event)
    if event_name == "push":
        return check_push(api, event)
    if event_name == "delete":
        return check_delete(event)
    return [Finding("notice", "-", "-", f"対象外のイベントです: {event_name}")]


def escape_annotation(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def report(findings: List[Finding], repo: str) -> None:
    for f in findings:
        if f.level == "violation":
            print(
                f"::error title=Branch governance violation::"
                + escape_annotation(f"{repo} / {f.branch} / {f.operation}: {f.message}")
            )
        elif f.level == "warning":
            print(
                f"::warning title=Branch governance warning::"
                + escape_annotation(f"{repo} / {f.branch} / {f.operation}: {f.message}")
            )
        else:
            print(f"{f.branch} / {f.operation}: {f.message}")

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        violations = [f for f in findings if f.level == "violation"]
        lines = [
            "## Branch governance check",
            "",
            f"Repository: `{repo}`",
            "",
            "**結果: " + ("違反あり" if violations else "違反なし") + "**",
            "",
            "| 判定 | ブランチ | 操作 | 内容 |",
            "|---|---|---|---|",
        ]
        labels = {"violation": "違反", "warning": "判定不能（警告）", "notice": "OK / 対象外"}
        for f in findings:
            msg = html.escape(f.message).replace("|", "\\|").replace(chr(13), " ").replace(chr(10), " ")
            lines.append(f"| {labels[f.level]} | `{f.branch}` | {f.operation} | {msg} |")
        lines.append("")
        lines.append(
            "※ 本チェックは違反を検知して失敗させるだけです。Push・マージ・ブランチの取り消しは行いません。"
        )
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


def main() -> int:
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    event_name = os.environ.get("GITHUB_EVENT_NAME", "")
    event_path = os.environ.get("GITHUB_EVENT_PATH", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    base_url = os.environ.get("GITHUB_API_URL", "https://api.github.com")

    if not (repo and event_path and token):
        print("::error::GITHUB_REPOSITORY / GITHUB_EVENT_PATH / GITHUB_TOKEN が未設定です")
        return 2

    with open(event_path, encoding="utf-8") as fh:
        event = json.load(fh)

    api = GitHubAPI(base_url, repo, token)
    try:
        findings = run_checks(event_name, event, api)
    except (CheckError, PolicyError) as exc:
        print(f"::error title=Branch governance: 判定不能::{escape_annotation(str(exc))}")
        print("判定不能のため失敗扱いにしています。API権限・一時的な障害を確認して再実行してください。")
        return 2

    report(findings, repo)
    return 1 if any(f.level == "violation" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
