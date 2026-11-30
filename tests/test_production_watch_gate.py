import unittest

from scripts.release.production_watch_gate import evaluate_production_watch


MAIN = "a" * 40
START = "2026-11-30T00:00:00Z"


def valid_inputs():
    workflows = [
        {
            "name": "TSM Production Build & Pages Deploy",
            "head_sha": MAIN,
            "event": "push",
            "status": "completed",
            "conclusion": "success",
            "check_suite_id": 100,
            "id": 1000,
            "run_started_at": START,
        },
        {
            "name": "Optional workflow",
            "head_sha": MAIN,
            "event": "push",
            "status": "completed",
            "conclusion": "success",
            "check_suite_id": 101,
            "id": 1001,
            "run_started_at": START,
        },
    ]
    checks = [
        {
            "name": "deployment build",
            "head_sha": MAIN,
            "check_suite_id": 100,
            "status": "completed",
            "conclusion": "success",
            "started_at": "2026-11-30T00:00:01Z",
        },
        {
            "name": "optional job",
            "head_sha": MAIN,
            "check_suite_id": 101,
            "status": "completed",
            "conclusion": "success",
            "started_at": "2026-11-30T00:00:02Z",
        },
    ]
    probes = [
        "root HTTP_REACHABLE",
        "atlas HTTP_REACHABLE",
        "cesium HTTP_REACHABLE",
    ]
    proof = {
        "gitSha": MAIN,
        "status": "REMOTE_SAMPLES_MATCH_BUILD",
        "receiptSha256": "b" * 64,
        "sampledFileCount": 3,
        "manifestedFileCount": 14040,
        "regulatoryAcceptance": False,
        "surveyAccuracyVerified": False,
    }
    return {
        "snapshot": {"mainSha": MAIN},
        "workflows": workflows,
        "checks": checks,
        "public_probe_lines": probes,
        "publication_status": "REMOTE_SAMPLES_MATCH_BUILD",
        "publication_proof": proof,
    }


class ProductionWatchGateTests(unittest.TestCase):
    def evaluate(self, **changes):
        values = valid_inputs()
        values.update(changes)
        return evaluate_production_watch(**values)

    def test_exact_main_deployment_and_publication_evidence_pass(self):
        result = self.evaluate()
        self.assertEqual(result["status"], "PASS")
        self.assertTrue(result["deploymentVerified"])
        self.assertEqual(result["publicRoutesReachable"], ["atlas", "cesium", "root"])
        self.assertEqual(result["failures"], [])

    def test_all_skipped_checks_cannot_satisfy_a_required_suite(self):
        values = valid_inputs()
        values["checks"][0]["conclusion"] = "skipped"
        result = evaluate_production_watch(**values)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("contains only skipped checks" in item for item in result["failures"]))

    def test_failed_exact_main_check_fails_gate(self):
        values = valid_inputs()
        values["checks"][0]["conclusion"] = "failure"
        result = evaluate_production_watch(**values)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("not complete and acceptable" in item for item in result["failures"]))

    def test_pull_request_workflow_event_is_rejected(self):
        values = valid_inputs()
        values["workflows"][0]["event"] = "pull_request"
        result = evaluate_production_watch(**values)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("unexpected event" in item for item in result["failures"]))

    def test_wrong_main_sha_and_wrong_check_sha_are_rejected(self):
        values = valid_inputs()
        values["snapshot"]["mainSha"] = "c" * 40
        result = evaluate_production_watch(**values)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("workflow head SHA" in item for item in result["failures"]))
        self.assertTrue(any("check-run head SHA" in item for item in result["failures"]))

    def test_public_route_failure_is_rejected(self):
        values = valid_inputs()
        values["public_probe_lines"] = ["root HTTP_REACHABLE", "atlas HTTP_REACHABLE"]
        result = evaluate_production_watch(**values)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("cesium" in item for item in result["failures"]))

    def test_publication_proof_must_not_claim_regulatory_or_survey_acceptance(self):
        values = valid_inputs()
        values["publication_proof"]["regulatoryAcceptance"] = True
        result = evaluate_production_watch(**values)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("regulatoryAcceptance=false" in item for item in result["failures"]))

    def test_skipped_optional_workflow_is_not_a_required_suite(self):
        values = valid_inputs()
        values["workflows"][1]["conclusion"] = "skipped"
        values["checks"][1]["conclusion"] = "skipped"
        result = evaluate_production_watch(**values)
        self.assertEqual(result["status"], "PASS")

    def test_earlier_check_attempt_is_not_used_when_latest_run_starts_later(self):
        values = valid_inputs()
        values["workflows"][0]["run_started_at"] = "2026-11-30T00:01:00Z"
        values["checks"][0]["started_at"] = "2026-11-30T00:00:01Z"
        result = evaluate_production_watch(**values)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("no returned check runs" in item for item in result["failures"]))


if __name__ == "__main__":
    unittest.main()
