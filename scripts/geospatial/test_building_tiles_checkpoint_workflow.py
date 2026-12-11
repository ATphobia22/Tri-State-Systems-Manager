#!/usr/bin/env python3
"""Fast contracts for the current Posey COPC checkpoint and production-only build workflow."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/building-3d-tiles.yml"
FILTER_SCRIPT = ROOT / "scripts/geospatial/filter_height_linked_buildings.py"


class BuildingTilesWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = WORKFLOW.read_text(encoding="utf-8")
        cls.filter_text = FILTER_SCRIPT.read_text(encoding="utf-8")

    def test_checkpoint_always_uploaded_before_height_acceptance_gate(self):
        checkpoint = re.search(
            r"- name: Preserve completed COPC checkpoint even if a later height gate rejects the build[^\n]*\n"
            r"\s*if: always\(\)\n\s*uses: actions/upload-artifact@",
            self.text,
        )
        self.assertIsNotNone(checkpoint)
        height_gate = self.text.index(
            "- name: Gate on all source-derived height-linked features (OBSERVED + DERIVED)"
        )
        self.assertLess(checkpoint.start(), height_gate)

    def test_retention_and_resume_remain_available(self):
        self.assertIn("name: tsm-copc-checkpoint-${{ github.run_id }}", self.text)
        self.assertIn("retention-days: 30", self.text)
        self.assertIn("inputs.resume_run_id != ''", self.text)
        self.assertIn("Restore checkpoint from a previous failed run", self.text)

    def test_main_and_manual_builds_are_strict_by_default(self):
        self.assertIn("if: github.event_name != 'pull_request'", self.text)
        self.assertIn("timeout-minutes: 360", self.text)
        self.assertIn("EXPECTED_BUILDINGS={p['official_feature_count']}", self.text)
        self.assertIn('--expected-count "$EXPECTED_BUILDINGS" --require-live', self.text)
        self.assertIn("official_sorted_objectids_sha256", self.text)
        self.assertIn("Validate final tileset with Cesium validator", self.text)
        self.assertIn("if len(ok) != expected:", self.text)
        self.assertIn("source-derived full 3D acceptance NOT met", self.text)
        self.assertNotIn("EXPECTED_BUILDINGS: '23082'", self.text)

    def test_pull_requests_never_start_the_six_hour_production_build(self):
        build = self.text.split("  build-tiles:", 1)[1]
        self.assertIn("if: github.event_name != 'pull_request'", build)
        self.assertIn("timeout-minutes: 360", build)
        self.assertIn("Acquire and elevation-join all Posey IGIO building footprints", build)
        self.assertNotIn("  contract-tests:", self.text)

    def test_workflow_only_edit_does_not_start_production_acquisition(self):
        push = self.text.split("\n  push:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertNotIn("- '.github/workflows/building-3d-tiles.yml'", push)
        self.assertIn("- 'scripts/geospatial/extract_derived_heights_copc.py'", push)
        self.assertIn("workflow_dispatch:", self.text)
        self.assertIn("concurrency:", self.text)
        self.assertIn(
            "group: building-3d-tiles-${{ github.event.pull_request.number || github.ref }}",
            self.text,
        )
        self.assertIn("cancel-in-progress: false", self.text)
        self.assertIn("if: github.event_name != 'pull_request'", self.text)

    def test_partial_visualization_is_explicitly_nonpublishable(self):
        self.assertIn('"publicationEligible": False', self.filter_text)
        self.assertIn('"engineeringUse": False', self.filter_text)
        self.assertIn('"regulatoryUse": False', self.filter_text)
        self.assertIn('"excludedObjectIdsSha256": excluded_ids_digest', self.filter_text)
        self.assertIn('"coverageClass": "COMPLETE_HEIGHT_LINKAGE" if unavailable == 0 else "PARTIAL_HEIGHT_LINKAGE"', self.filter_text)
        self.assertIn(
            "Visualization-only subset. Unavailable source-height features are excluded, never assigned synthetic heights.",
            self.filter_text,
        )

    def test_checkpoint_artifacts_are_diagnostic_only(self):
        self.assertIn("/tmp/tsm-igio/copc-checkpoint/", self.text)
        self.assertIn("if-no-files-found: ignore", self.text)


if __name__ == "__main__":
    unittest.main()
