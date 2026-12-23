#!/usr/bin/env python3
"""Validate TSM's cross-module integration, worker, assurance and release contracts.

This validator uses only the Python standard library so the architecture gate
can run in air-gapped and minimal CI environments without a service dependency.
It validates references and trust boundaries; it does not certify controls or
grant deployment authorization.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

INTEGRATION_PATH = "architecture/contracts/tsm-platform-integration-v1.json"
ASSURANCE_PATH = "data/compliance/assurance-profiles-v1.json"
WORKER_PATH = "data/compliance/tsm-worker-catalog-v1.json"
DISTRIBUTION_PATH = "data/compliance/tsm-distribution-channels-v1.json"
OSCAL_PATH = "data/compliance/oscal/tsm-product-assurance.component-definition.json"

VALID_PLANES = {
    "EVIDENCE_DATA_GOVERNANCE",
    "SCIENTIFIC_SIMULATION",
    "GOVERNANCE_DECISION",
    "PUBLIC_EXPERIENCE_VISUALIZATION",
}
VALID_AUTONOMY = {"S1_ADVISE", "S2_HUMAN_GATED"}
VALID_CHANNEL_STATES = {
    "AUTOMATED_WEB_DEPLOYMENT",
    "AUTOMATED_COMMIT_BOUND_RELEASE",
    "ON_DEMAND_RELEASE",
    "SPECIALIZED_NATIVE_RELEASE",
    "BUILD_AND_RUNTIME_VALIDATION_ONLY",
    "PRIVATE_MONOREPO_WORKSPACES",
}


def load_json(root: Path, relative_path: str) -> dict[str, Any]:
    """Load one JSON object and reject non-object roots."""
    path = root / relative_path
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"{relative_path}: top-level JSON value must be an object")
    return value


def _resolve_repository_path(root: Path, relative_path: Any, errors: list[str], context: str) -> None:
    if not isinstance(relative_path, str) or not relative_path.strip():
        errors.append(f"{context}: repository path must be a non-empty string")
        return
    candidate_text = Path(relative_path)
    if candidate_text.is_absolute() or ".." in candidate_text.parts or "\\" in relative_path:
        errors.append(f"{context}: unsafe repository-relative path: {relative_path}")
        return
    root_resolved = root.resolve()
    candidate = (root / candidate_text).resolve()
    if candidate != root_resolved and root_resolved not in candidate.parents:
        errors.append(f"{context}: path escapes repository root: {relative_path}")
        return
    if not candidate.exists():
        errors.append(f"{context}: referenced path does not exist: {relative_path}")


def _validate_paths(root: Path, values: Any, errors: list[str], context: str) -> None:
    if not isinstance(values, list) or not values:
        errors.append(f"{context}: ownerPaths/verificationPaths must be a non-empty list")
        return
    for relative_path in values:
        _resolve_repository_path(root, relative_path, errors, context)


def _validate_acyclic(modules: list[dict[str, Any]], errors: list[str]) -> None:
    graph = {
        module.get("id"): module.get("dependsOn", [])
        for module in modules
        if isinstance(module, dict) and isinstance(module.get("id"), str)
    }
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node_id: str, trail: tuple[str, ...]) -> None:
        if node_id in visiting:
            cycle = " -> ".join((*trail, node_id))
            errors.append(f"architecture dependency cycle detected: {cycle}")
            return
        if node_id in visited:
            return
        visiting.add(node_id)
        for dependency in graph.get(node_id, []):
            if dependency in graph:
                visit(dependency, (*trail, node_id))
        visiting.remove(node_id)
        visited.add(node_id)

    for module_id in graph:
        visit(module_id, ())


def validate_documents(
    root: Path,
    integration: dict[str, Any],
    assurance: dict[str, Any],
    workers: dict[str, Any],
    distribution: dict[str, Any],
    oscal_document: dict[str, Any],
) -> list[str]:
    """Return all validation errors without mutating repository files."""
    errors: list[str] = []

    if integration.get("schemaVersion") != "1.0.0":
        errors.append("integration graph schemaVersion must be 1.0.0")
    for key in ("authorityModel", "moduleCatalog", "capabilityRegistry"):
        _resolve_repository_path(root, integration.get(key), errors, f"integration.{key}")

    modules = integration.get("modules")
    if not isinstance(modules, list) or not modules:
        errors.append("integration.modules must be a non-empty list")
        modules = []
    module_ids: set[str] = set()
    for index, module in enumerate(modules):
        if not isinstance(module, dict):
            errors.append(f"integration.modules[{index}] must be an object")
            continue
        module_id = module.get("id")
        if not isinstance(module_id, str) or not module_id:
            errors.append(f"integration.modules[{index}].id is required")
            continue
        if module_id in module_ids:
            errors.append(f"duplicate architecture module id: {module_id}")
        module_ids.add(module_id)
        if module.get("plane") not in VALID_PLANES:
            errors.append(f"{module_id}: invalid architecture plane")
        _validate_paths(root, module.get("ownerPaths"), errors, f"module {module_id}")
        dependencies = module.get("dependsOn", [])
        if not isinstance(dependencies, list):
            errors.append(f"{module_id}: dependsOn must be a list")
            continue
        for dependency in dependencies:
            if dependency == module_id:
                errors.append(f"{module_id}: module cannot depend on itself")
            elif dependency not in {item.get("id") for item in modules if isinstance(item, dict)}:
                errors.append(f"{module_id}: unknown dependency {dependency}")
    _validate_acyclic(modules, errors)

    if assurance.get("schemaVersion") != "1.0.0":
        errors.append("assurance profiles schemaVersion must be 1.0.0")
    profiles = assurance.get("profiles")
    if not isinstance(profiles, list):
        errors.append("assurance.profiles must be a list")
        profiles = []
    profile_by_id = {
        profile.get("id"): profile
        for profile in profiles
        if isinstance(profile, dict) and isinstance(profile.get("id"), str)
    }
    required_profile_ids = {"tsm-product-assurance", "tsm-federal-deployment"}
    if set(profile_by_id) != required_profile_ids:
        errors.append("assurance profiles must contain exactly product assurance and federal deployment profiles")

    product = profile_by_id.get("tsm-product-assurance")
    if product is not None:
        _resolve_repository_path(root, product.get("oscalArtifact"), errors, "product assurance OSCAL artifact")
        if product.get("controlMappingState") != "NOT_ASSESSED":
            errors.append("product control mapping must remain NOT_ASSESSED until evidence-backed review completes")
        claims = product.get("claims", {})
        for claim in ("fismaCompliant", "fedrampAuthorized", "authorityToOperateGranted", "section508ConformanceAsserted"):
            if claims.get(claim) is not False:
                errors.append(f"product assurance must not assert {claim}")

    federal = profile_by_id.get("tsm-federal-deployment")
    if federal is not None:
        if federal.get("status") != "BLOCKED_PENDING_AGENCY_SYSTEM_INPUTS":
            errors.append("federal deployment profile must remain blocked pending agency system inputs")
        for key in ("controlBaseline", "systemCategorization", "deploymentEnvironment", "agency", "systemOwner", "authorizingOfficial"):
            if federal.get(key) is not None:
                errors.append(f"federal deployment field {key} must not be guessed or pre-populated")
        if federal.get("authorizationDecision") != "NOT_PROVIDED":
            errors.append("federal authorizationDecision must remain NOT_PROVIDED")
        federal_claims = federal.get("claims", {})
        for claim in ("fismaCompliant", "fedrampAuthorized", "authorityToOperateGranted", "authorizationCanBeGrantedByCi"):
            if federal_claims.get(claim) is not False:
                errors.append(f"federal profile must not assert {claim}")
        required_inputs = federal.get("requiredInputs")
        if not isinstance(required_inputs, list) or len(required_inputs) < 8:
            errors.append("federal profile must retain the agency-specific intake requirements")

    if workers.get("schemaVersion") != "1.0.0":
        errors.append("worker catalog schemaVersion must be 1.0.0")
    worker_list = workers.get("workers")
    if not isinstance(worker_list, list) or not worker_list:
        errors.append("worker catalog must contain at least one worker")
        worker_list = []
    worker_ids: set[str] = set()
    for index, worker in enumerate(worker_list):
        if not isinstance(worker, dict):
            errors.append(f"workers[{index}] must be an object")
            continue
        worker_id = worker.get("id")
        if not isinstance(worker_id, str) or not worker_id:
            errors.append(f"workers[{index}].id is required")
            continue
        if worker_id in worker_ids:
            errors.append(f"duplicate worker id: {worker_id}")
        worker_ids.add(worker_id)
        if worker.get("moduleId") not in module_ids:
            errors.append(f"{worker_id}: moduleId must resolve to the integration graph")
        if worker.get("autonomyLevel") not in VALID_AUTONOMY:
            errors.append(f"{worker_id}: autonomy level must be S1_ADVISE or S2_HUMAN_GATED")
        if worker.get("llmRequired") is not False:
            errors.append(f"{worker_id}: LLM services cannot be a required worker dependency")
        if worker.get("humanApprovalBeforeMutation") is not True:
            errors.append(f"{worker_id}: external mutation must have a human approval gate")
        _validate_paths(root, worker.get("verificationPaths"), errors, f"worker {worker_id}")
        skills = worker.get("agentSkillRefs")
        if not isinstance(skills, list) or not skills:
            errors.append(f"{worker_id}: agentSkillRefs must identify the review/process skills")
        else:
            for skill_uri in skills:
                if not isinstance(skill_uri, str) or not skill_uri.startswith("skills://plugins/agent-skills/") or not skill_uri.endswith("/skill.md"):
                    errors.append(f"{worker_id}: invalid Agent Skills process reference {skill_uri}")
        if worker.get("workerKind") == "HUMAN_REVIEW_GATE":
            if worker.get("executionMode") != "HUMAN_INVOCATION_ONLY" or worker.get("command") is not None:
                errors.append(f"{worker_id}: human review gate cannot be represented as an automated command")
        elif not isinstance(worker.get("command"), str) or not worker.get("command").strip():
            errors.append(f"{worker_id}: automated worker requires a concrete command")

    if distribution.get("schemaVersion") != "1.0.0":
        errors.append("distribution catalog schemaVersion must be 1.0.0")
    if distribution.get("coreLicense") != "Apache-2.0":
        errors.append("this integration must preserve the current Apache-2.0 core license")
    channels = distribution.get("channels")
    if not isinstance(channels, list) or not channels:
        errors.append("distribution.channels must be a non-empty list")
        channels = []
    channel_ids: set[str] = set()
    for index, channel in enumerate(channels):
        if not isinstance(channel, dict):
            errors.append(f"distribution.channels[{index}] must be an object")
            continue
        channel_id = channel.get("id")
        if not isinstance(channel_id, str) or not channel_id:
            errors.append(f"distribution.channels[{index}].id is required")
            continue
        if channel_id in channel_ids:
            errors.append(f"duplicate distribution channel id: {channel_id}")
        channel_ids.add(channel_id)
        if channel.get("state") not in VALID_CHANNEL_STATES:
            errors.append(f"{channel_id}: invalid distribution channel state")
        _resolve_repository_path(root, channel.get("workflowPath"), errors, f"distribution channel {channel_id} workflow")
        _resolve_repository_path(root, channel.get("contractPath"), errors, f"distribution channel {channel_id} contract")
    required_envelope = distribution.get("commonReleaseEnvelope", {}).get("required", [])
    expected_envelope = {"repository", "commit", "build_workflow_run", "artifact_name", "artifact_sha256", "sbom_reference", "provenance_reference", "license_report"}
    if not expected_envelope.issubset(set(required_envelope)):
        errors.append("common release envelope is missing required artifact identity/provenance fields")

    component_definition = oscal_document.get("component-definition")
    if not isinstance(component_definition, dict):
        errors.append("OSCAL document must contain component-definition root element")
    else:
        metadata = component_definition.get("metadata", {})
        if metadata.get("oscal-version") != "1.1.2":
            errors.append("TSM product component must target OSCAL 1.1.2")
        if not metadata.get("last-modified") or not metadata.get("version") or not metadata.get("title"):
            errors.append("OSCAL component definition metadata is incomplete")
        components = component_definition.get("components")
        if not isinstance(components, list) or not components:
            errors.append("OSCAL component definition must declare at least one component")
        else:
            for component in components:
                if not isinstance(component, dict) or component.get("type") != "software" or not component.get("title") or not component.get("description"):
                    errors.append("OSCAL product component requires type=software, title and description")
                    break
                if component.get("control-implementations"):
                    errors.append("product OSCAL component cannot claim control implementations until separately assessed")

    return errors


def validate_platform(root: Path) -> list[str]:
    """Load canonical files and validate all cross-module contracts."""
    integration = load_json(root, INTEGRATION_PATH)
    assurance = load_json(root, ASSURANCE_PATH)
    workers = load_json(root, WORKER_PATH)
    distribution = load_json(root, DISTRIBUTION_PATH)
    oscal_document = load_json(root, OSCAL_PATH)
    return validate_documents(root, integration, assurance, workers, distribution, oscal_document)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2], help="TSM repository root")
    arguments = parser.parse_args(argv)
    try:
        errors = validate_platform(arguments.root.resolve())
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        errors = [f"unable to load platform contract: {exc}"]
    result = {
        "validator": "tsm-platform-integration",
        "schemaVersion": "1.0.0",
        "status": "PASS" if not errors else "FAIL",
        "errorCount": len(errors),
        "errors": errors,
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
