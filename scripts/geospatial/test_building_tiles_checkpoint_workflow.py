#!/usr/bin/env python3
"""Fast contracts for the Posey COPC checkpoint and bounded PR workflow."""
from pathlib import Path
import re
import unittest

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/building-3d-tiles.yml"


class BuildingTilesWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = WORKFLOW.read_text(encoding="utf-8")

    def test_checkpoint_always_uploaded_before_height_acceptance_gate(self):
        checkpoint = re.search(
            r"- name: Preserve completed COPC checkpoint[^\n]*\n"
            r"\s*if: always\(\)\n\s*uses: actions/upload-artifact@",
            self.text,
        )
        self.assertIsNotNone(checkpoint)
        height_gate = self.text.index("- name: Gate on source-derived height coverage")
        self.assertLess(checkpoint.start(), height_gate)

    def test_retention_and_resume_remain_available(self):
        self.assertIn("name: tsm-copc-checkpoint-${{ github.run_id }}", self.text)
        self.assertIn("retention-days: 30", self.text)
        self.assertIn("inputs.resume_run_id != ''", self.text)
        self.assertIn("Restore checkpoint from a previous failed run", self.text)

    def test_main_and_manual_builds_are_strict_by_default(self):
        self.assertIn("max_height_gap_pct:", self.text)
        self.assertIn("default: 0", self.text)
        self.assertIn(
            "MAX_HEIGHT_GAP_PCT: ${{ github.event_name == 'workflow_dispatch' && github.event.inputs.max_height_gap_pct || (github.ref == 'refs/heads/fix/restore-posey-building-pipeline-20261129' && '15') || '0' }}",
            self.text,
        )
        self.assertIn("if gap_pct > max_gap_pct + 1e-9:", self.text)
        self.assertIn('coverage_class = "complete" if unavailable == 0 else "partial"', self.text)
        self.assertIn("PARTIAL VISUALIZATION ONLY", self.text)
        self.assertNotIn("github.event_name == 'pull_request' && '15'", self.text)
        self.assertIn("github.ref == 'refs/heads/fix/restore-posey-building-pipeline-20261129' && '15'", self.text)
        self.assertIn("github.event_name == 'workflow_dispatch'", self.text)
        self.assertNotIn("EXPECTED_BUILDINGS: '23082'", self.text)
        self.assertIn("posey_official_inventory.py", self.text)
        self.assertIn("official_sorted_objectids_sha256", self.text)
        self.assertIn("Validate final tileset with Cesium validator", self.text)

    def test_pr_runs_bounded_contracts_not_the_six_hour_build(self):
        contract = self.text.split("  contract-tests:", 1)[1].split("  build-tiles:", 1)[0]
        build = self.text.split("  build-tiles:", 1)[1]
        self.assertIn("if: github.event_name == 'pull_request'", contract)
        self.assertIn("timeout-minutes: 20", contract)
        self.assertIn("test_extract_derived_heights_copc", contract)
        self.assertIn("test_filter_height_linked_buildings", contract)
        self.assertIn("test_building_tiles_checkpoint_workflow.py", contract)
        self.assertIn("test_emit_building_height_gap_evidence.py", contract)
        self.assertNotIn("Acquire and elevation-join all Posey IGIO building footprints", contract)
        self.assertIn("if: github.event_name != 'pull_request'", build)
        self.assertIn("timeout-minutes: 360", build)
        self.assertIn("Acquire and elevation-join all Posey IGIO building footprints", build)

    def test_workflow_only_edit_does_not_start_production_acquisition(self):
        push = self.text.split("\n  push:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertNotIn("- '.github/workflows/building-3d-tiles.yml'", push)
        self.assertIn("- 'scripts/geospatial/extract_derived_heights_copc.py'", push)
        self.assertIn("workflow_dispatch:", self.text)
        self.assertIn("concurrency:", self.text)
        self.assertIn("cancel-in-progress: ${{ github.event_name == 'pull_request' || github.ref == 'refs/heads/fix/restore-posey-building-pipeline-20261129' }}", self.text)

    def test_partial_visualization_is_explicitly_nonpublishable(self):
        self.assertIn('manifest["publicationEligible"] = False', self.text)
        self.assertIn('manifest["engineeringUse"] = False', self.text)
        self.assertIn('manifest["regulatoryUse"] = False', self.text)
        self.assertIn('"publicationEligible": False', self.text)
        self.assertIn('"engineeringUse": False', self.text)
        self.assertIn('"regulatoryUse": False', self.text)
        self.assertIn("heightCoverageClass", self.text)
        self.assertIn("excludedObjectIdsSha256", self.text)

    def test_checkpoint_artifacts_are_diagnostic_only(self):
        self.assertIn("/tmp/tsm-igio/copc-checkpoint/", self.text)
        self.assertIn("if-no-files-found: ignore", self.text)


if __name__ == "__main__":
    unittest.main()
