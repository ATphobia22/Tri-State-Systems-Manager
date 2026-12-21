from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from scripts.architecture.validate_platform_integration import (
    ASSURANCE_PATH,
    DISTRIBUTION_PATH,
    INTEGRATION_PATH,
    OSCAL_PATH,
    WORKER_PATH,
    load_json,
    validate_documents,
    validate_platform,
)

ROOT = Path(__file__).resolve().parents[2]


def _documents() -> tuple[dict, dict, dict, dict, dict]:
    return (
        load_json(ROOT, INTEGRATION_PATH),
        load_json(ROOT, ASSURANCE_PATH),
        load_json(ROOT, WORKER_PATH),
        load_json(ROOT, DISTRIBUTION_PATH),
        load_json(ROOT, OSCAL_PATH),
    )


class PlatformIntegrationContractTests(unittest.TestCase):
    def test_checked_in_contracts_and_references_are_valid(self) -> None:
        errors = validate_platform(ROOT)
        self.assertEqual(errors, [], "\n".join(errors))

    def test_dependency_cycles_are_rejected(self) -> None:
        integration, assurance, workers, distribution, oscal_document = _documents()
        integration = copy.deepcopy(integration)
        module = integration["modules"][0]
        module["dependsOn"] = [integration["modules"][-1]["id"]]
        errors = validate_documents(ROOT, integration, assurance, workers, distribution, oscal_document)
        self.assertTrue(any("cycle detected" in error for error in errors), errors)

    def test_path_traversal_in_owner_path_is_rejected(self) -> None:
        integration, assurance, workers, distribution, oscal_document = _documents()
        integration = copy.deepcopy(integration)
        integration["modules"][0]["ownerPaths"].append("../../outside.json")
        errors = validate_documents(ROOT, integration, assurance, workers, distribution, oscal_document)
        self.assertTrue(any("unsafe repository-relative path" in error for error in errors), errors)

    def test_unknown_worker_module_is_rejected(self) -> None:
        integration, assurance, workers, distribution, oscal_document = _documents()
        workers = copy.deepcopy(workers)
        workers["workers"][0]["moduleId"] = "nonexistent-module"
        errors = validate_documents(ROOT, integration, assurance, workers, distribution, oscal_document)
        self.assertTrue(any("moduleId must resolve" in error for error in errors), errors)

    def test_agent_workers_are_human_gated_and_do_not_require_paid_llms(self) -> None:
        _, _, workers, _, _ = _documents()
        for worker in workers["workers"]:
            self.assertFalse(worker["llmRequired"], worker["id"])
            self.assertTrue(worker["humanApprovalBeforeMutation"], worker["id"])
            self.assertIn(worker["autonomyLevel"], {"S1_ADVISE", "S2_HUMAN_GATED"})
            self.assertTrue(worker["agentSkillRefs"], worker["id"])

    def test_federal_profile_cannot_claim_baseline_or_authorization(self) -> None:
        _, assurance, _, _, _ = _documents()
        federal = next(profile for profile in assurance["profiles"] if profile["id"] == "tsm-federal-deployment")
        self.assertEqual(federal["status"], "BLOCKED_PENDING_AGENCY_SYSTEM_INPUTS")
        self.assertIsNone(federal["controlBaseline"])
        self.assertEqual(federal["authorizationDecision"], "NOT_PROVIDED")
        self.assertFalse(federal["claims"]["authorityToOperateGranted"])

    def test_distribution_channels_do_not_claim_container_publication(self) -> None:
        _, _, _, distribution, _ = _documents()
        container = next(channel for channel in distribution["channels"] if channel["id"] == "container-validation")
        self.assertEqual(container["state"], "BUILD_AND_RUNTIME_VALIDATION_ONLY")
        self.assertIsNone(container["releaseArtifact"])

    def test_oscal_component_does_not_assert_unassessed_control_implementation(self) -> None:
        _, _, _, _, oscal_document = _documents()
        component_definition = oscal_document["component-definition"]
        self.assertEqual(component_definition["metadata"]["oscal-version"], "1.1.2")
        self.assertTrue(component_definition["components"])
        self.assertFalse(any(component.get("control-implementations") for component in component_definition["components"]))


if __name__ == "__main__":
    unittest.main()
