#!/usr/bin/env python3
"""Delete only remote branches proven integrated into the repository's default branch."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from typing import Any, Sequence
from urllib.parse import quote


@dataclass(frozen=True)
class Branch:
    name: str
    sha: str
    protected: bool


class GitHubApiError(RuntimeError):
    """Raised when a required GitHub API request fails."""


def run_gh_api(endpoint: str, *options: str) -> Any:
    command = ["gh", "api", *options, endpoint]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip() or "unknown GitHub CLI error"
        raise GitHubApiError(f"GitHub API request failed for {endpoint}: {detail}")
    output = completed.stdout.strip()
    if not output:
        return None
    try:
        return json.loads(output)
    except json.JSONDecodeError as exc:
        raise GitHubApiError(f"GitHub API returned invalid JSON for {endpoint}: {exc}") from exc


def run_gh_pages(endpoint: str) -> list[dict[str, Any]]:
    payload = run_gh_api(endpoint, "--paginate", "--slurp")
    if not isinstance(payload, list):
        raise GitHubApiError(f"Paginated endpoint returned an unexpected payload: {endpoint}")
    records: list[dict[str, Any]] = []
    for page in payload:
        if not isinstance(page, list):
            raise GitHubApiError(f"Paginated endpoint returned a non-list page: {endpoint}")
        records.extend(record for record in page if isinstance(record, dict))
    return records


def branch_is_reserved(name: str, default_branch: str) -> bool:
    return (
        name == default_branch
        or name in {"master", "develop"}
        or name == "release"
        or name.startswith("release/")
        or name == "hotfix"
        or name.startswith("hotfix/")
    )


def collect_open_pull_request_refs(pull_requests: list[dict[str, Any]]) -> set[str]:
    refs: set[str] = set()
    for pull_request in pull_requests:
        head = pull_request.get("head")
        base = pull_request.get("base")
        if isinstance(head, dict) and isinstance(head.get("ref"), str):
            refs.add(head["ref"])
        if isinstance(base, dict) and isinstance(base.get("ref"), str):
            refs.add(base["ref"])
    return refs


def collect_merged_default_branch_heads(
    pull_requests: list[dict[str, Any]],
    repository: str,
    default_branch: str,
) -> dict[tuple[str, str], str]:
    """Map exact same-repository PR heads to merge commits for later default-branch ancestry checks."""
    evidence: dict[tuple[str, str], str] = {}
    for pull_request in pull_requests:
        if not pull_request.get("merged_at"):
            continue
        head = pull_request.get("head")
        base = pull_request.get("base")
        if not isinstance(head, dict) or not isinstance(base, dict):
            continue
        head_repo = head.get("repo")
        base_repo = base.get("repo")
        if not isinstance(head_repo, dict) or not isinstance(base_repo, dict):
            continue
        if head_repo.get("full_name") != repository or base_repo.get("full_name") != repository:
            continue
        # Stacked PRs may merge into a feature branch first. Their merge commit
        # is considered only if it is later proven to be an ancestor of default.
        ref = head.get("ref")
        head_sha = head.get("sha")
        merge_sha = pull_request.get("merge_commit_sha")
        if isinstance(ref, str) and ref and isinstance(head_sha, str) and head_sha and isinstance(merge_sha, str) and merge_sha:
            evidence[(ref, head_sha)] = merge_sha
    return evidence


def comparison_proves_ancestor(comparison: dict[str, Any] | None) -> bool:
    return (
        isinstance(comparison, dict)
        and comparison.get("status") in {"ahead", "identical"}
        and comparison.get("behind_by") == 0
    )


def comparison_proves_no_unique_work(comparison: dict[str, Any] | None) -> bool:
    """Return true only when GitHub explicitly reports an empty file diff."""
    return isinstance(comparison, dict) and comparison.get("files") == []


def deletion_decision(
    branch: Branch,
    default_branch: str,
    open_pull_request_refs: set[str],
    comparison: dict[str, Any] | None,
    current_sha: str | None,
    merged_pr_commit_is_on_default: bool = False,
) -> tuple[bool, str]:
    if branch_is_reserved(branch.name, default_branch):
        return False, "default or long-lived branch"
    if branch.protected:
        return False, "GitHub reports branch protection"
    if branch.name in open_pull_request_refs:
        return False, "branch is referenced by an open pull request"
    if current_sha != branch.sha:
        return False, "branch tip changed during verification"
    if comparison_proves_ancestor(comparison):
        return True, "exact branch tip is an ancestor of the default branch"
    if comparison_proves_no_unique_work(comparison):
        return True, "branch tree has no unique file changes from the default branch"
    if merged_pr_commit_is_on_default:
        return True, "exact branch tip matches a merged PR to the default branch whose merge commit remains on the default branch"
    if not isinstance(comparison, dict):
        return False, "ancestry comparison evidence is unavailable"
    return False, "branch tip and any corresponding merged-PR commit are not proven to be on the default branch"


def branch_ref_path(branch_name: str) -> str:
    return quote(branch_name, safe="/")


def get_default_branch(repository: str) -> tuple[str, str]:
    metadata = run_gh_api(f"repos/{repository}")
    if not isinstance(metadata, dict):
        raise GitHubApiError("Repository metadata is unavailable.")
    default_branch = metadata.get("default_branch")
    if not isinstance(default_branch, str) or not default_branch:
        raise GitHubApiError("Repository has no readable default branch.")
    commit = run_gh_api(f"repos/{repository}/commits/{quote(default_branch, safe='/')}")
    if not isinstance(commit, dict) or not isinstance(commit.get("sha"), str):
        raise GitHubApiError("Default-branch commit SHA is unavailable.")
    return default_branch, commit["sha"]


def get_open_pull_request_refs(repository: str) -> set[str]:
    pull_requests = run_gh_pages(f"repos/{repository}/pulls?state=open&per_page=100")
    return collect_open_pull_request_refs(pull_requests)


def get_merged_default_branch_heads(repository: str, default_branch: str) -> dict[tuple[str, str], str]:
    pull_requests = run_gh_pages(f"repos/{repository}/pulls?state=closed&per_page=100")
    return collect_merged_default_branch_heads(pull_requests, repository, default_branch)


def get_current_branch_sha(repository: str, branch_name: str) -> str | None:
    ref_path = branch_ref_path(branch_name)
    payload = run_gh_api(f"repos/{repository}/git/ref/heads/{ref_path}")
    if not isinstance(payload, dict):
        return None
    obj = payload.get("object")
    if not isinstance(obj, dict):
        return None
    sha = obj.get("sha")
    return sha if isinstance(sha, str) else None


def compare_branch_to_default(repository: str, candidate_sha: str, default_sha: str) -> dict[str, Any]:
    payload = run_gh_api(f"repos/{repository}/compare/{candidate_sha}...{default_sha}")
    if not isinstance(payload, dict):
        raise GitHubApiError("Commit comparison returned an unexpected payload.")
    return payload


def delete_branch(repository: str, branch_name: str) -> None:
    ref_path = branch_ref_path(branch_name)
    run_gh_api(f"repos/{repository}/git/refs/heads/{ref_path}", "-X", "DELETE")


def parse_branch(payload: dict[str, Any]) -> Branch | None:
    name = payload.get("name")
    commit = payload.get("commit")
    sha = commit.get("sha") if isinstance(commit, dict) else None
    if not isinstance(name, str) or not name or not isinstance(sha, str) or not sha:
        return None
    return Branch(name=name, sha=sha, protected=payload.get("protected") is True)


def merged_pr_commit_is_integrated(
    repository: str,
    branch: Branch,
    default_sha: str,
    merged_heads: dict[tuple[str, str], str],
) -> bool:
    merge_sha = merged_heads.get((branch.name, branch.sha))
    if not merge_sha:
        return False
    try:
        return comparison_proves_ancestor(compare_branch_to_default(repository, merge_sha, default_sha))
    except GitHubApiError:
        return False


def run_cleanup(repository: str, apply: bool) -> int:
    default_branch, default_sha = get_default_branch(repository)
    branches_payload = run_gh_pages(f"repos/{repository}/branches?per_page=100")
    open_refs = get_open_pull_request_refs(repository)
    merged_heads = get_merged_default_branch_heads(repository, default_branch)
    print(f"Repository: {repository}")
    print(f"Default branch: {default_branch} @ {default_sha}")
    print(f"Remote branches inspected: {len(branches_payload)}")
    print(f"Open pull-request head/base refs protected: {len(open_refs)}")
    print(f"Exact merged-PR heads to default considered: {len(merged_heads)}")
    print("Mode: APPLY" if apply else "Mode: DRY RUN")

    candidates = 0
    deleted = 0
    errors = 0

    for payload in branches_payload:
        branch = parse_branch(payload)
        if branch is None:
            print("SKIP malformed branch record")
            continue
        if branch_is_reserved(branch.name, default_branch):
            print(f"SKIP {branch.name}: default or long-lived branch")
            continue
        if branch.protected:
            print(f"SKIP {branch.name}: GitHub reports branch protection")
            continue
        if branch.name in open_refs:
            print(f"SKIP {branch.name}: referenced by an open pull request")
            continue

        try:
            comparison = compare_branch_to_default(repository, branch.sha, default_sha)
            current_sha = get_current_branch_sha(repository, branch.name)
        except GitHubApiError as exc:
            print(f"SKIP {branch.name}: unable to read branch/ancestry evidence ({exc})")
            continue

        merged_integrated = False
        if not comparison_proves_ancestor(comparison):
            merged_integrated = merged_pr_commit_is_integrated(
                repository, branch, default_sha, merged_heads
            )

        eligible, reason = deletion_decision(
            branch, default_branch, open_refs, comparison, current_sha, merged_integrated
        )
        if not eligible:
            print(f"SKIP {branch.name}: {reason}")
            continue

        # The Git refs DELETE API has no expected-SHA conditional, so re-read all
        # mutable evidence immediately before deleting and fail closed on changes.
        try:
            fresh_default_branch, fresh_default_sha = get_default_branch(repository)
            if fresh_default_branch != default_branch:
                print(f"SKIP {branch.name}: default branch changed during verification")
                continue
            fresh_open_refs = get_open_pull_request_refs(repository)
            fresh_merged_heads = get_merged_default_branch_heads(repository, fresh_default_branch)
            fresh_sha = get_current_branch_sha(repository, branch.name)
            fresh_comparison = compare_branch_to_default(
                repository, branch.sha, fresh_default_sha
            )
        except GitHubApiError as exc:
            print(f"SKIP {branch.name}: final safety recheck failed ({exc})")
            continue

        fresh_merged_integrated = False
        if not comparison_proves_ancestor(fresh_comparison):
            fresh_merged_integrated = merged_pr_commit_is_integrated(
                repository, branch, fresh_default_sha, fresh_merged_heads
            )
        final_eligible, final_reason = deletion_decision(
            branch, default_branch, fresh_open_refs, fresh_comparison, fresh_sha, fresh_merged_integrated
        )
        if not final_eligible:
            print(f"SKIP {branch.name}: final safety recheck: {final_reason}")
            continue

        candidates += 1
        if not apply:
            print(f"WOULD DELETE {branch.name} @ {branch.sha}: {reason}")
            continue

        try:
            delete_branch(repository, branch.name)
            deleted += 1
            print(f"DELETED {branch.name} @ {branch.sha}: {reason}")
        except GitHubApiError as exc:
            errors += 1
            print(f"ERROR deleting {branch.name}: {exc}", file=sys.stderr)

    print(f"Summary: eligible={candidates}, deleted={deleted}, errors={errors}")
    return 1 if errors else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Safely prune only unprotected remote branches proven integrated into the default branch."
    )
    parser.add_argument("--repository", required=True, help="GitHub repository in owner/name form.")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Delete eligible branches. Without this flag, the script performs a dry run.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run_cleanup(args.repository, args.apply)
    except GitHubApiError as exc:
        print(f"Branch cleanup aborted safely: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
