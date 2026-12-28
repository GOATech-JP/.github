#!/usr/bin/env python3
"""GOATech-JP ブランチ管理ルールの違反検知（検知のみ。Revert・復元・PRクローズは行わない）。

Reusable Workflow（reusable-branch-governance.yml）から呼び出される。
標準ライブラリのみを使用し、ubuntu-latest / ローカルの Python 3 で動作する。

判定対象:
  - pull_request : 統合ブランチ宛てPRのレビュアー指定（未指定・指定解除後の未指定）
  - push         : staging / main への直接Push（main は限定例外あり）、統合ブランチへのForce Push
  - delete       : 統合ブランチの削除

PRのタイトル・本文・ブランチ上のコードは一切読み込まず、実行もしない。
GitHub API から取得するのはメタデータ（レビュアー、レビュー履歴、コミットに紐づくPR）のみ。
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple

# 統合ブランチ（PRに関するルールはマージ先がこれらの場合に適用する）
INTEGRATION_BRANCHES = {"develop", "change-requests", "staging", "main"}
# 直接Pushを禁止するブランチ（developは直接Push可）
DIRECT_PUSH_FORBIDDEN = {"staging", "main"}
# push event の commits 配列は上限があるため、この件数に達した場合は「途中切れ」として扱う
PUSH_COMMITS_PAYLOAD_LIMIT = 20
API_VERSION = "2022-11-28"
MAX_PAGES = 50
POLICY_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "hooks", "branch-governance-policy.txt")
)


class CheckError(Exception):
    """判定不能（API取得失敗など）。違反ではなくチェックを完了できなかったことを示す。"""


def load_exception_policy() -> Tuple[str, Set[str]]:
    """例外対象のユーザーIDとリポジトリを共通ポリシーファイルから読む。"""
    try:
        with open(POLICY_PATH, encoding="utf-8") as fh:
            lines = fh.readlines()
    except OSError as exc:
        raise CheckError("共通例外ルールを読み込めません") from exc

    user_id: Optional[str] = None
    repositories: Set[str] = set()
    for line in lines:
        fields = line.split()
        if not fields or fields[0].startswith("#"):
            continue
        if fields[0] == "user_id" and len(fields) == 2 and fields[1].isdigit() and user_id is None:
            user_id = fields[1]
        elif fields[0] == "repository" and len(fields) == 2 and "/" in fields[1]:
            repositories.add(fields[1])
        else:
            raise CheckError("共通例外ルールの形式が不正です")

    if user_id is None or not repositories:
        raise CheckError("共通例外ルールにユーザーIDまたは対象リポジトリがありません")
    return user_id, repositories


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

    def _request(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        url = f"{self.base_url}/repos/{self.repository}/{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": API_VERSION,
                "User-Agent": "branch-governance-check",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise CheckError(f"GitHub API が HTTP {exc.code} を返しました: {path}") from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise CheckError(f"GitHub API への接続または応答の解析に失敗しました: {path}") from exc

    def get(self, path: str) -> Any:
        return self._request(path)

    def get_all(self, path: str) -> List[Any]:
        """per_page=100 で全ページを取得する。"""
        items: List[Any] = []
        for page in range(1, MAX_PAGES + 1):
            batch = self._request(path, {"per_page": 100, "page": page})
            items.extend(batch)
            if len(batch) < 100:
                return items
        raise CheckError(f"ページ数が上限を超えました: {path}")


def check_pull_request(api: GitHubAPI, event: Dict[str, Any]) -> List[Finding]:
    """統合ブランチ宛てPRに、レビュアー（個人またはチーム）が1人以上指定されているか判定する。

    判定ルール:
      - 現在の requested_reviewers / requested_teams が1つ以上ある → OK
      - レビュー履歴（作成者以外によるレビュー）が1つ以上ある → OK
        （レビュー提出後は GitHub が requested_reviewers から除外するため、履歴で補完する）
      - どちらも無い → 違反
    """
    pr_event = event["pull_request"]
    number = pr_event["number"]
    action = event.get("action", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")

    # 最新状態を API から取得する（イベントペイロードは古い場合があるため）
    pr = api.get(f"pulls/{number}")
    base = pr["base"]["ref"]
    if base not in INTEGRATION_BRANCHES:
        return [Finding("notice", base, "PRレビュアー判定", f"PR #{number} のマージ先は統合ブランチではないため対象外です")]

    author = (pr.get("user") or {}).get("login")
    requested_users = [
        u["login"] for u in pr.get("requested_reviewers", []) if u.get("login") and u["login"] != author
    ]
    requested_teams = [t.get("slug") for t in pr.get("requested_teams", []) if t.get("slug")]

    reviews = api.get_all(f"pulls/{number}/reviews")
    reviewers_with_review = sorted(
        {
            r["user"]["login"]
            for r in reviews
            if (r.get("user") or {}).get("login")
            and r["user"]["login"] != author
            and r.get("state") != "PENDING"
        }
    )

    if requested_users or requested_teams or reviewers_with_review:
        detail = []
        if requested_users:
            detail.append("指定中: " + ", ".join(requested_users))
        if requested_teams:
            detail.append("指定中チーム: " + ", ".join(requested_teams))
        if reviewers_with_review:
            detail.append("レビュー提出済み: " + ", ".join(reviewers_with_review))
        return [Finding("notice", base, "PRレビュアー判定", f"PR #{number} OK（" + " / ".join(detail) + "）")]

    if action == "review_request_removed":
        operation = "レビュアー指定解除後の未指定"
    else:
        operation = "PR作成・更新時のレビュアー未指定"
    return [
        Finding(
            "violation",
            base,
            operation,
            f"PR #{number} に統合ブランチ宛てのレビュアーが1人も指定されておらず、レビュー履歴もありません（リポジトリ: {repo}）。",
        )
    ]


def classify_push_commits(
    api: GitHubAPI, event: Dict[str, Any], branch: str, repository: str
) -> Optional[Finding]:
    """staging / main への Push が PR 経由（マージ）かを判定する。

    各コミットについて「マージ先が branch の、マージ済みPRに紐づいているか」を確認する。
      - 全コミットが紐づく → PR経由（Merge Commit / Squash / Rebase のいずれも対象）→ OK
      - 1つも紐づかない    → 直接Push（許可された main の例外を除き違反）
      - 一部のみ紐づく     → 対象4リポジトリの main は実行者IDで例外判定、それ以外は警告
    """
    after = event["after"]
    commit_ids = [c["id"] for c in event.get("commits", []) if c.get("id")]
    truncated = len(event.get("commits", [])) >= PUSH_COMMITS_PAYLOAD_LIMIT
    if truncated:
        commit_ids = [after]
    elif after not in commit_ids:
        commit_ids.append(after)

    via_pr = []
    not_via_pr = []
    for sha in commit_ids:
        prs = api.get_all(f"commits/{sha}/pulls")
        merged_into_branch = any(
            pr.get("merged_at") and (pr.get("base") or {}).get("ref") == branch for pr in prs
        )
        (via_pr if merged_into_branch else not_via_pr).append(sha)

    short = lambda s: s[:7]  # noqa: E731
    if not not_via_pr:
        return None

    if branch == "main":
        allowed_user_id, allowed_repositories = load_exception_policy()
        if repository in allowed_repositories:
            sender = event.get("sender")
            actor_id = (sender or {}).get("id") if isinstance(sender, dict) else None
            if (
                event.get("forced") is False
                and event.get("deleted") is False
                and type(actor_id) is int
                and str(actor_id) == allowed_user_id
            ):
                return Finding(
                    "notice",
                    branch,
                    "直接Push例外",
                    f"{repository} / {branch} / 実行者 ID {actor_id}: "
                    "許可ユーザーによる通常Pushの例外を適用しました。",
                )
            if via_pr:
                return Finding(
                    "violation",
                    branch,
                    "直接Push",
                    "許可対象リポジトリの main へのPushに、マージ済みPRに紐づかないコミットが含まれています。"
                    "実行者を確認できないか、例外条件を満たさないため違反です。",
                )

    if not via_pr:
        suffix = "（コミット一覧が上限を超えたため先頭のみ判定）" if truncated else ""
        return Finding(
            "violation",
            branch,
            "直接Push",
            f"マージ済みPRに紐づかないPushです（対象コミット: {', '.join(short(s) for s in not_via_pr)}）{suffix}。"
            "変更はfeatureブランチからPRを作成してください。",
        )
    return Finding(
        "warning",
        branch,
        "直接Push（判定不能）",
        "PR経由のコミットと、PRに紐づかないコミットが混在しているため判定できません"
        f"（PRに紐づかないコミット: {', '.join(short(s) for s in not_via_pr)}）。内容を確認してください。",
    )


def check_push(api: GitHubAPI, event: Dict[str, Any], repository: Optional[str] = None) -> List[Finding]:
    ref = event.get("ref", "")
    if not ref.startswith("refs/heads/"):
        return []
    branch = ref[len("refs/heads/"):]
    if branch not in INTEGRATION_BRANCHES:
        return []  # feature 等の統合ブランチ以外は対象外
    if event.get("deleted"):
        # 削除は delete イベントで判定する（二重報告を避ける）
        return []

    findings: List[Finding] = []
    if event.get("forced"):
        findings.append(
            Finding("violation", branch, "Force Push", "統合ブランチへのForce Pushが行われました。")
        )
    if branch in DIRECT_PUSH_FORBIDDEN:
        finding = classify_push_commits(
            api, event, branch, repository if repository is not None else os.environ.get("GITHUB_REPOSITORY", "")
        )
        if finding:
            findings.append(finding)
    if not findings:
        findings.append(Finding("notice", branch, "Push判定", "違反はありません"))
    return findings


def check_delete(event: Dict[str, Any]) -> List[Finding]:
    if event.get("ref_type") != "branch":
        return []
    branch = event.get("ref", "")
    if branch not in INTEGRATION_BRANCHES:
        return []
    return [Finding("violation", branch, "ブランチ削除", "統合ブランチが削除されました。")]


def run_checks(event_name: str, event: Dict[str, Any], api: GitHubAPI) -> List[Finding]:
    if event_name == "pull_request":
        if event.get("action") == "closed":
            return []
        return check_pull_request(api, event)
    if event_name == "push":
        return check_push(api, event, os.environ.get("GITHUB_REPOSITORY", ""))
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
            msg = f.message.replace("|", "\\|")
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
    except CheckError as exc:
        print(f"::error title=Branch governance: 判定不能::{escape_annotation(str(exc))}")
        print("判定不能のため失敗扱いにしています。API権限・一時的な障害を確認して再実行してください。")
        return 2

    report(findings, repo)
    return 1 if any(f.level == "violation" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
