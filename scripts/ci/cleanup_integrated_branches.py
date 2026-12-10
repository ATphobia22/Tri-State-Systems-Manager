#!/usr/bin/env python3
"""Delete only remote branches proven to be fully integrated into the default branch."""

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
        or name.startswith("release")
        or name.startswith("hotfix")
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


def deletion_decision(
    branch: Branch,
    default_branch: str,
    open_pull_request_refs: set[str],
    comparison: dict[str, Any] | None,
    current_sha: str | None,
) -> tuple[bool, str]:
    if branch_is_reserved(branch.name, default_branch):
        return False, "default or long-lived branch"
    if branch.protected:
        return False, "GitHub reports branch protection"
    if branch.name in open_pull_request_refs:
        return False, "branch is referenced by an open pull request"
    if current_sha != branch.sha:
        return False, "branch tip changed during verification"
    if not isinstance(comparison, dict):
        return False, "comparison evidence is unavailable"
    if comparison.get("status") not in {"ahead", "identical"}:
        return False, "branch tip is not proven to be an ancestor of the default branch"
    if comparison.get("behind_by") != 0:
        return False, "branch contains commits absent from the default branch"
    return True, "exact branch tip is an ancestor of the default branch"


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


def compare_branch_to_default(repository: str, branch_sha: str, default_sha: str) -> dict[str, Any]:
    payload = run_gh_api(f"repos/{repository}/compare/{branch_sha}...{default_sha}")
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


def run_cleanup(repository: str, apply: bool) -> int:
    default_branch, default_sha = get_default_branch(repository)
    branches_payload = run_gh_pages(f"repos/{repository}/branches?per_page=100")
    open_refs = get_open_pull_request_refs(repository)
    print(f"Repository: {repository}")
    print(f"Default branch: {default_branch} @ {default_sha}")
    print(f"Remote branches inspected: {len(branches_payload)}")
    print(f"Open pull-request head/base refs protected: {len(open_refs)}")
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
            print(f"SKIP {branch.name}: unable to prove ancestry ({exc})")
            continue

        eligible, reason = deletion_decision(
            branch, default_branch, open_refs, comparison, current_sha
        )
        if not eligible:
            print(f"SKIP {branch.name}: {reason}")
            continue

        try:
            fresh_open_refs = get_open_pull_request_refs(repository)
            fresh_sha = get_current_branch_sha(repository, branch.name)
        except GitHubApiError as exc:
            print(f"SKIP {branch.name}: final safety recheck failed ({exc})")
            continue

        final_eligible, final_reason = deletion_decision(
            branch, default_branch, fresh_open_refs, comparison, fresh_sha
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
            print(f"DELETED {branch.name} @ {branch.sha}")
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
