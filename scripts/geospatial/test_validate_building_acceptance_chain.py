#!/usr/bin/env python3
"""Regression tests for individual authoritative building acceptance records."""
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock
from pathlib import Path

SCRIPT = Path(__file__).with_name("validate_building_acceptance_chain.py")
SPEC = importlib.util.spec_from_file_location("building_acceptance", SCRIPT)
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)


def valid_feature():
    return {
        "type": "Feature",
        "properties": {
            "OBJECTID": 123,
            "lidarHeightStatus": "OK",
            "heightProvenance": "OBSERVED",
            "lidarHeightM": 10.0,
            "lidarHeightFt": 32.8083989501,
            "lidarGroundElevM": 100.0,
            "lidarRoofElevM": 110.0,
            "lidarRoofPoints": 150,
            "lidarGroundPoints": 15,
            "lidarSource": "sample-classified-point-cloud",
            "lidarHeightMethod": "sample-roof-ground-difference",
            "lidarHeightUncertaintyM": 0.1,
            "lidarHeightConfidence": "MEDIUM",
            "canopyOcclusionStatus": "NOT_FLAGGED_BY_CLASS_5_SCREEN",
            "lidarHeightDatum": "NAVD88",
            "achievedLod": 2,
            "roofPlanes": [{"normal": [0.0, 0.0, 1.0], "d": 10.0, "inlier_count": 120}],
        },
    }


class BuildingAcceptanceRegressionTests(unittest.TestCase):
    def validate(self, feature):
        violations = []
        sid = validator.validate_feature(feature, 0, violations)
        self.assertEqual(sid, 123)
        return violations

    def test_valid_consistent_heights_and_lod2(self):
        self.assertEqual(self.validate(valid_feature()), [])

    def test_height_unit_mismatch_is_rejected(self):
        feature = valid_feature()
        feature["properties"]["lidarHeightFt"] = 100.0
        self.assertTrue(any("disagree" in msg for msg in self.validate(feature)))

    def test_negative_imperial_height_is_rejected(self):
        feature = valid_feature()
        feature["properties"]["lidarHeightFt"] = -1.0
        self.assertTrue(any("positive" in msg for msg in self.validate(feature)))

    def test_malformed_roof_plane_reports_violation(self):
        for malformed in (None, "not a plane", [1, 2, 3]):
            with self.subTest(malformed=malformed):
                feature = valid_feature()
                feature["properties"]["roofPlanes"] = [malformed]
                self.assertTrue(any("must be an object" in msg for msg in self.validate(feature)))

    def test_missing_metric_height_is_reported_without_exception(self):
        feature = valid_feature()
        feature["properties"]["lidarHeightM"] = None
        self.assertTrue(any("height must be finite" in msg for msg in self.validate(feature)))

    def test_boolean_lod_does_not_count_as_lod1(self):
        feature = valid_feature()
        feature["properties"]["achievedLod"] = True
        self.assertTrue(any("achievedLod must be 1 or 2" in msg for msg in self.validate(feature)))

    def test_conflicting_objectid_aliases_are_rejected(self):
        feature = valid_feature()
        feature["properties"]["igioObjectId"] = 999
        violations = []
        sid = validator.validate_feature(feature, 0, violations)
        self.assertIsNone(sid)
        self.assertTrue(any("conflicting source OBJECTID aliases" in msg for msg in violations))

    def test_matching_numeric_and_string_objectid_aliases_remain_accepted(self):
        feature = valid_feature()
        feature["properties"]["igioObjectId"] = "123"
        feature["properties"]["sourceObjectId"] = 123.0
        self.assertEqual(self.validate(feature), [])

    def test_tree_margin_derived_height_requires_low_confidence(self):
        feature = valid_feature()
        feature["properties"]["heightProvenance"] = "DERIVED"
        feature["properties"]["heightQuality"] = "DERIVED_TREE_MARGIN"
        feature["properties"]["lidarHeightConfidence"] = "MEDIUM"
        self.assertTrue(any("DERIVED_TREE_MARGIN requires LOW confidence" in msg for msg in self.validate(feature)))
        feature["properties"]["lidarHeightConfidence"] = "LOW"
        self.assertFalse(any("DERIVED_TREE_MARGIN requires LOW confidence" in msg for msg in self.validate(feature)))

    def test_boolean_lidar_point_counts_are_rejected(self):
        for field in ("lidarRoofPoints", "lidarGroundPoints"):
            with self.subTest(field=field):
                feature = valid_feature()
                feature["properties"][field] = True
                self.assertTrue(any("qualifying" in msg for msg in self.validate(feature)))

    def run_cli(self, features, allow_incomplete=True):
        with tempfile.TemporaryDirectory(prefix="tsm-building-acceptance-") as temp:
            path = Path(temp) / "features.geojson"
            path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
            argv = ["validate_building_acceptance_chain.py", "--geojson", str(path),
                    "--expected-count", str(len(features))]
            if allow_incomplete:
                argv.append("--allow-incomplete")
            with mock.patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()):
                return validator.main()

    def unavailable_feature(self):
        feature = valid_feature()
        props = feature["properties"]
        props["lidarHeightStatus"] = "UNAVAILABLE"
        props["achievedLod"] = 1
        props["lodNote"] = "No source-derived height; footprint-only diagnostic LOD"
        props.pop("roofPlanes", None)
        return feature

    def test_allow_incomplete_accepts_only_height_gap_for_diagnostic_output(self):
        self.assertEqual(self.run_cli([self.unavailable_feature()]), 0)

    def test_allow_incomplete_does_not_suppress_non_height_integrity_violations(self):
        feature = self.unavailable_feature()
        feature["properties"]["simulated"] = True
        self.assertEqual(self.run_cli([feature]), 1)

    def test_allow_incomplete_does_not_suppress_duplicate_source_ids(self):
        first = self.unavailable_feature()
        second = self.unavailable_feature()
        second["properties"]["OBJECTID"] = 123
        self.assertEqual(self.run_cli([first, second]), 1)

    def test_boolean_inlier_count_is_not_an_integer_count(self):
        feature = valid_feature()
        feature["properties"]["roofPlanes"][0]["inlier_count"] = True
        self.assertTrue(any("100 inliers" in msg for msg in self.validate(feature)))


if __name__ == "__main__":
    unittest.main()
