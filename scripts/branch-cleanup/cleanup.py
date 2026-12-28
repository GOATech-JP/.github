#!/usr/bin/env python3
"""Delete a merged PR's source branch only when all safety checks pass."""

import base64
import html
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

INTEGRATION_BRANCHES = {"main", "develop", "staging", "change-requests"}
API_VERSION = "2022-11-28"
MAX_PAGES = 50


class GitHubAPIError(Exception):
    """GitHub API request failed or returned an unusable response."""


@dataclass
class Result:
    status: str
    repository: str
    branch: str
    reason: str
    pull_request: Optional[int] = None


class GitHubAPI:
    def __init__(
        self,
        base_url: str,
        repository: str,
        token: str,
        git_runner: Any = subprocess.run,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.repository = repository
        self.token = token
        self.git_runner = git_runner

    def request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        url = f"{self.base_url}/{path.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(
            url,
            method=method,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": API_VERSION,
                "User-Agent": "branch-cleanup",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = response.read()
                return json.loads(body.decode("utf-8")) if body else None
        except urllib.error.HTTPError as exc:
            raise GitHubAPIError(f"GitHub API returned HTTP {exc.code}: {method} {path}") from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise GitHubAPIError(f"GitHub API request failed: {method} {path}") from exc

    def get_open_pulls(self, repository: str) -> List[Dict[str, Any]]:
        pulls: List[Dict[str, Any]] = []
        for page in range(1, MAX_PAGES + 1):
            batch = self.request(
                "GET",
                f"repos/{repository}/pulls",
                {"state": "open", "per_page": 100, "page": page},
            )
            if not isinstance(batch, list):
                raise GitHubAPIError("GitHub API returned an invalid open pull request list")
            pulls.extend(batch)
            if len(batch) < 100:
                return pulls
        raise GitHubAPIError("Open pull request pagination limit exceeded")

    def delete_branch(self, repository: str, branch: str, expected_sha: str) -> None:
        if not re.fullmatch(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", expected_sha):
            raise GitHubAPIError("Expected branch SHA is invalid")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise GitHubAPIError("Repository name is invalid")

        encoded_token = base64.b64encode(f"x-access-token:{self.token}".encode("utf-8")).decode("ascii")
        env = os.environ.copy()
        env.pop("GIT_CONFIG_PARAMETERS", None)
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
        env["GIT_CONFIG_VALUE_0"] = f"AUTHORIZATION: basic {encoded_token}"
        env["GIT_TERMINAL_PROMPT"] = "0"
        command = [
            "git",
            "-c",
            "credential.helper=",
            "push",
            "--porcelain",
            f"--force-with-lease=refs/heads/{branch}:{expected_sha}",
            f"https://github.com/{repository}.git",
            f":refs/heads/{branch}",
        ]
        try:
            result = self.git_runner(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=60,
                env=env,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise GitHubAPIError("Conditional branch deletion could not be executed") from exc
        if result.returncode != 0:
            raise GitHubAPIError(
                f"Conditional branch deletion was rejected (git exit code {result.returncode})"
            )


def skip(repository: str, branch: str, reason: str, number: Optional[int] = None) -> Result:
    return Result("skipped", repository, branch or "-", reason, number)


def get_branch_sha(api: GitHubAPI, repository: str, branch: str) -> str:
    encoded_branch = urllib.parse.quote(branch, safe="")
    data = api.request("GET", f"repos/{repository}/branches/{encoded_branch}")
    sha = ((data or {}).get("commit") or {}).get("sha") if isinstance(data, dict) else None
    if not isinstance(sha, str) or not re.fullmatch(
        r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", sha
    ):
        raise GitHubAPIError("GitHub API returned an invalid branch SHA")
    return sha


def branch_used_by_open_pull(open_pulls: List[Dict[str, Any]], repository: str, branch: str, number: int) -> bool:
    for open_pr in open_pulls:
        if not isinstance(open_pr, dict):
            raise GitHubAPIError("GitHub API returned an invalid pull request")
        head = open_pr.get("head")
        base = open_pr.get("base")
        if not isinstance(head, dict) or not isinstance(base, dict):
            raise GitHubAPIError("GitHub API returned incomplete pull request branch data")
        head_repo = head.get("repo")
        head_is_this_repository = (
            isinstance(head_repo, dict) and head_repo.get("full_name") == repository
        )
        if open_pr.get("number") == number:
            continue
        if base.get("ref") == branch or (head_is_this_repository and head.get("ref") == branch):
            return True
    return False


def cleanup(event: Dict[str, Any], api: GitHubAPI, repository: str, dry_run: bool) -> Result:
    if not isinstance(event, dict):
        return skip(repository, "-", "Event payload is invalid")
    pr = event.get("pull_request")
    if not isinstance(pr, dict):
        return skip(repository, "-", "Pull request event data is missing")

    number = pr.get("number")
    head = pr.get("head") or {}
    base = pr.get("base") or {}
    if not isinstance(head, dict) or not isinstance(base, dict):
        return skip(repository, "-", "Source or target branch data is unavailable", number)
    branch = head.get("ref")
    branch = branch if isinstance(branch, str) and branch else "-"
    result_skip = lambda reason: skip(repository, branch, reason, number)  # noqa: E731

    if event.get("action") != "closed" or pr.get("merged") is not True:
        return result_skip("PR was not merged")
    if not isinstance(number, int) or isinstance(number, bool):
        return result_skip("PR number is unavailable")
    if branch == "-":
        return result_skip("Source branch name is unavailable")

    head_repo = head.get("repo") if isinstance(head, dict) else None
    base_repo = base.get("repo") if isinstance(base, dict) else None
    head_full_name = head_repo.get("full_name") if isinstance(head_repo, dict) else None
    base_full_name = base_repo.get("full_name") if isinstance(base_repo, dict) else None
    if not head_full_name or head_full_name != base_full_name or base_full_name != repository:
        return result_skip("Source and target repositories are not the same repository")

    if branch in INTEGRATION_BRANCHES:
        return result_skip("Source branch is a protected integration branch")

    merged_head_sha = head.get("sha")
    if not isinstance(merged_head_sha, str) or not re.fullmatch(
        r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", merged_head_sha
    ):
        return result_skip("Merged source SHA is unavailable")

    try:
        repo_data = api.request("GET", f"repos/{repository}")
        default_branch = repo_data.get("default_branch") if isinstance(repo_data, dict) else None
        if not isinstance(default_branch, str) or not default_branch:
            raise GitHubAPIError("Repository default branch is unavailable")
        if branch == default_branch:
            return result_skip("Source branch is the repository default branch")

        initial_sha = get_branch_sha(api, repository, branch)
        if initial_sha != merged_head_sha:
            return result_skip("Source branch has commits newer than the merged PR")

        open_pulls = api.get_open_pulls(repository)
        if branch_used_by_open_pull(open_pulls, repository, branch, number):
            return result_skip("Source or target branch is used by another open PR")

        latest_repo_data = api.request("GET", f"repos/{repository}")
        latest_default_branch = (
            latest_repo_data.get("default_branch") if isinstance(latest_repo_data, dict) else None
        )
        if latest_default_branch != default_branch:
            return result_skip("Repository default branch changed during validation")

        latest_open_pulls = api.get_open_pulls(repository)
        if branch_used_by_open_pull(latest_open_pulls, repository, branch, number):
            return result_skip("Source or target branch is used by another open PR")

        latest_sha = get_branch_sha(api, repository, branch)
        if latest_sha != merged_head_sha:
            return result_skip("Source branch changed during validation")
    except GitHubAPIError as exc:
        return Result("failed", repository, branch, f"判定中にAPIエラーが発生したため削除しません: {exc}", number)

    if dry_run:
        return Result("dry-run", repository, branch, "削除条件を満たしました（Dry Runのため削除していません）", number)

    try:
        api.delete_branch(repository, branch, latest_sha)
    except GitHubAPIError as exc:
        return Result("failed", repository, branch, f"条件付き削除に失敗しました: {exc}", number)
    return Result("deleted", repository, branch, "すべての条件を確認し、マージ元ブランチを削除しました", number)


def markdown_cell(value: str) -> str:
    escaped = value.replace("|", "\\|").replace("\r", " ").replace("\n", " ").replace("`", "\\`")
    return html.escape(escaped, quote=False)


def parse_dry_run(value: str) -> bool:
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False
    raise ValueError("DRY_RUN must be either true or false")


def report(result: Result, summary_path: Optional[str]) -> None:
    number = (
        f"PR #{result.pull_request}"
        if isinstance(result.pull_request, int) and not isinstance(result.pull_request, bool)
        else "PR不明"
    )
    line = (
        f"- **{markdown_cell(result.status)}**: `{markdown_cell(result.repository)}` / "
        f"`{markdown_cell(result.branch)}` / {number} - {markdown_cell(result.reason)}"
    )
    print(line)
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as summary:
            summary.write("## Branch cleanup\n\n")
            summary.write(f"Repository: `{markdown_cell(result.repository)}`\n\n")
            summary.write("| 結果 | ブランチ | PR | 理由 |\n|---|---|---|---|\n")
            summary.write(
                f"| {markdown_cell(result.status)} | `{markdown_cell(result.branch)}` | "
                f"{number} | {markdown_cell(result.reason)} |\n"
            )


def main() -> int:
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    event_path = os.environ.get("GITHUB_EVENT_PATH", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    try:
        dry_run = parse_dry_run(os.environ.get("DRY_RUN", "true"))
    except ValueError as exc:
        result = Result("failed", repository or "-", "-", str(exc))
        report(result, os.environ.get("GITHUB_STEP_SUMMARY"))
        return 1

    if not repository or not event_path or not token:
        result = Result("failed", repository or "-", "-", "必要なGitHub Actions環境変数がありません")
        report(result, os.environ.get("GITHUB_STEP_SUMMARY"))
        return 1

    try:
        with open(event_path, encoding="utf-8") as event_file:
            event = json.load(event_file)
    except (OSError, ValueError):
        result = Result("failed", repository, "-", "イベントJSONを読み込めません")
        report(result, os.environ.get("GITHUB_STEP_SUMMARY"))
        return 1

    api = GitHubAPI(os.environ.get("GITHUB_API_URL", "https://api.github.com"), repository, token)
    if not isinstance(event, dict):
        result = Result("failed", repository, "-", "イベントJSONの形式が不正です")
    else:
        result = cleanup(event, api, repository, dry_run)
    try:
        report(result, os.environ.get("GITHUB_STEP_SUMMARY"))
    except OSError as exc:
        print(f"::error::Job Summaryへ出力できません: {exc}", file=sys.stderr)
        return 1
    return 1 if result.status == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
