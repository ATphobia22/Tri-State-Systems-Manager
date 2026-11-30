"""Fail-closed evaluation for exact-main CI and public publication evidence."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

_ACCEPTED_CONCLUSIONS = {"success", "neutral", "skipped"}
_SHA256 = re.compile(r"^[a-f0-9]{64}$", re.IGNORECASE)
_GIT_SHA = re.compile(r"^[a-f0-9]{40}$", re.IGNORECASE)
_REQUIRED_PUBLIC_ROUTES = {"root", "atlas", "cesium"}
_DEPLOYMENT_WORKFLOW = "TSM Production Build & Pages Deploy"


def evaluate_production_watch(
    snapshot: dict[str, Any],
    workflows: list[dict[str, Any]],
    checks: list[dict[str, Any]],
    public_probe_lines: list[str],
    publication_status: str,
    publication_proof: dict[str, Any] | None,
) -> dict[str, Any]:
    """Evaluate only checks belonging to exact-main non-PR workflow runs."""
    failures: list[str] = []
    main_sha = snapshot.get("mainSha")
    if not isinstance(main_sha, str) or not _GIT_SHA.fullmatch(main_sha):
        failures.append("snapshot mainSha is missing or is not a 40-character Git SHA")

    if not isinstance(workflows, list) or not workflows:
        workflows = []
        failures.append("no exact-main push/workflow_dispatch workflow runs were captured")

    suite_ids: set[int] = set()
    required_suite_ids: set[int] = set()
    suite_context: dict[int, dict[str, Any]] = {}
    deployment_ok = False
    for run in workflows:
        if not isinstance(run, dict):
            failures.append("workflow snapshot contains a non-object entry")
            continue
        name = str(run.get("name") or "<unnamed workflow>")
        if run.get("head_sha") != main_sha:
            failures.append(f"{name}: workflow head SHA does not match the snapshotted main SHA")
        if run.get("event") not in {"push", "workflow_dispatch"}:
            failures.append(f"{name}: unexpected event {run.get('event')!r} in exact-main workflow set")
        if run.get("status") != "completed" or run.get("conclusion") not in _ACCEPTED_CONCLUSIONS:
            failures.append(
                f"{name}: workflow is not complete and acceptable "
                f"(status={run.get('status')!r}, conclusion={run.get('conclusion')!r})"
            )
        suite_id = run.get("check_suite_id")
        run_id = run.get("id")
        run_started_at = run.get("run_started_at")
        if isinstance(suite_id, int) and not isinstance(suite_id, bool):
            suite_ids.add(suite_id)
            if run.get("conclusion") != "skipped":
                required_suite_ids.add(suite_id)
        else:
            failures.append(f"{name}: missing exact-main check_suite_id")
        if not isinstance(run_id, int) or isinstance(run_id, bool):
            failures.append(f"{name}: missing exact-main workflow run ID")
        if isinstance(suite_id, int) and not isinstance(suite_id, bool):
            suite_context[suite_id] = {"run_started_at": run_started_at}
        if not isinstance(run_started_at, str) or not run_started_at:
            failures.append(f"{name}: missing latest workflow run start timestamp")
        if (
            name == _DEPLOYMENT_WORKFLOW
            and run.get("head_sha") == main_sha
            and run.get("status") == "completed"
            and run.get("conclusion") == "success"
        ):
            deployment_ok = True

    if not deployment_ok:
        failures.append("no successful TSM Production Build & Pages Deploy run exists for exact main")

    scoped_checks: list[dict[str, Any]] = []
    for check in checks:
        if not isinstance(check, dict):
            continue
        suite_id = check.get("check_suite_id")
        if not isinstance(suite_id, int) or isinstance(suite_id, bool):
            continue
        context = suite_context.get(suite_id)
        if context is None:
            continue  # Includes PR checks that happen to share the main commit SHA.
        started_at = check.get("started_at")
        run_started_at = context.get("run_started_at")
        if not isinstance(started_at, str) or not started_at:
            failures.append(f"{check.get('name') or '<unnamed check>'}: check run has no start timestamp")
        elif isinstance(run_started_at, str) and started_at < run_started_at:
            continue  # Ignore a failed earlier attempt when a later attempt is the selected workflow run.
        scoped_checks.append(check)

    if not scoped_checks:
        failures.append("no check runs were captured for the exact-main workflow run attempts")

    checks_by_suite: dict[int, int] = {}
    non_skipped_checks_by_suite: dict[int, int] = {}
    for check in scoped_checks:
        suite_id = check.get("check_suite_id")
        if isinstance(suite_id, int):
            checks_by_suite[suite_id] = checks_by_suite.get(suite_id, 0) + 1
        name = str(check.get("name") or "<unnamed check>")
        if check.get("head_sha") != main_sha:
            failures.append(f"{name}: check-run head SHA does not match exact main")
        conclusion = check.get("conclusion")
        if check.get("status") != "completed" or conclusion not in _ACCEPTED_CONCLUSIONS:
            failures.append(
                f"{name}: check run is not complete and acceptable "
                f"(status={check.get('status')!r}, conclusion={conclusion!r})"
            )
        elif conclusion != "skipped":
            non_skipped_checks_by_suite[suite_id] = non_skipped_checks_by_suite.get(suite_id, 0) + 1
    for suite_id in sorted(required_suite_ids):
        if checks_by_suite.get(suite_id, 0) == 0:
            failures.append(f"exact-main check suite {suite_id} has no returned check runs")
        elif non_skipped_checks_by_suite.get(suite_id, 0) == 0:
            failures.append(f"exact-main check suite {suite_id} contains only skipped checks")

    reachable: set[str] = set()
    for line in public_probe_lines:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1] == "HTTP_REACHABLE":
            reachable.add(parts[0])
    for route in sorted(_REQUIRED_PUBLIC_ROUTES - reachable):
        failures.append(f"anonymous public route {route!r} was not independently reachable")

    if publication_status.strip() != "REMOTE_SAMPLES_MATCH_BUILD":
        failures.append(
            "exact-main publication status is not REMOTE_SAMPLES_MATCH_BUILD "
            f"(status={publication_status.strip()!r})"
        )

    if not isinstance(publication_proof, dict):
        failures.append("build-pinned public publication proof is missing or invalid JSON")
    else:
        proof = publication_proof
        if proof.get("gitSha") != main_sha:
            failures.append("publication proof Git SHA does not match exact main")
        if proof.get("status") != "REMOTE_SAMPLES_MATCH_BUILD":
            failures.append("publication proof does not confirm remote samples match the build")
        if not isinstance(proof.get("receiptSha256"), str) or not _SHA256.fullmatch(proof["receiptSha256"]):
            failures.append("publication proof has no valid build-receipt SHA-256")
        sampled = proof.get("sampledFileCount")
        manifested = proof.get("manifestedFileCount")
        if not isinstance(sampled, int) or sampled < 1:
            failures.append("publication proof contains no verified public file samples")
        if not isinstance(manifested, int) or manifested < sampled:
            failures.append("publication proof manifest count is missing or smaller than sampled count")
        if proof.get("regulatoryAcceptance") is not False:
            failures.append("publication proof must explicitly keep regulatoryAcceptance=false")
        if proof.get("surveyAccuracyVerified") is not False:
            failures.append("publication proof must explicitly keep surveyAccuracyVerified=false")

    return {
        "status": "PASS" if not failures else "FAIL",
        "mainSha": main_sha,
        "workflowRunCount": len(workflows),
        "exactMainCheckRunCount": len(scoped_checks),
        "exactMainCheckSuiteCount": len(suite_ids),
        "deploymentVerified": deployment_ok,
        "publicRoutesReachable": sorted(reachable & _REQUIRED_PUBLIC_ROUTES),
        "publicationStatus": publication_status.strip(),
        "failures": failures,
    }


def _read_json(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--workflows", required=True)
    parser.add_argument("--checks", required=True)
    parser.add_argument("--public-probe", required=True)
    parser.add_argument("--publication-status", required=True)
    parser.add_argument("--publication-proof", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)

    try:
        snapshot = _read_json(args.snapshot)
        workflows = _read_json(args.workflows)
        checks = _read_json(args.checks)
    except (OSError, json.JSONDecodeError, TypeError) as error:
        print(f"Required production watch snapshot could not be read: {error}", file=sys.stderr)
        return 2
    try:
        public_probe_lines = Path(args.public_probe).read_text(encoding="utf-8").splitlines()
    except OSError:
        public_probe_lines = []
    try:
        publication_status = Path(args.publication_status).read_text(encoding="utf-8")
    except OSError:
        publication_status = ""
    try:
        publication_proof = _read_json(args.publication_proof)
    except (OSError, json.JSONDecodeError):
        publication_proof = None

    result = evaluate_production_watch(
        snapshot,
        workflows,
        checks,
        public_probe_lines,
        publication_status,
        publication_proof,
    )

    Path(args.output).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
