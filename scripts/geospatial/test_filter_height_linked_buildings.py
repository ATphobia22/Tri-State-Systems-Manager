#!/usr/bin/env python3
"""Tests for source-height-only building tile input filtering."""
import json
import tempfile
import unittest
from pathlib import Path

import importlib.util

MODULE_PATH = Path(__file__).with_name("filter_height_linked_buildings.py")
SPEC = importlib.util.spec_from_file_location("filter_height_linked_buildings", MODULE_PATH)
filter_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(filter_module)
filter_height_linked = filter_module.filter_height_linked


def feature(object_id, status="OK", provenance="OBSERVED", height_m=10.0):
    props = {"OBJECTID": object_id, "igioObjectId": object_id, "lidarHeightStatus": status}
    if status == "OK":
        props.update({
            "heightProvenance": provenance,
            "lidarHeightM": height_m,
            "lidarHeightFt": height_m * 3.280839895013123,
        })
    return {"type": "Feature", "properties": props, "geometry": {"type": "Point", "coordinates": [0, 0]}}


class HeightLinkedFilterTests(unittest.TestCase):
    def test_filters_only_unavailable_height_features_and_writes_nonpublishable_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.geojson"
            output = root / "filtered.geojson"
            receipt = root / "coverage.json"
            source.write_text(json.dumps({
                "type": "FeatureCollection",
                "features": [feature(1), feature(2, "tree-confound-unreliable:stddev=20.0ft")],
            }))
            result = filter_height_linked(source, output, receipt, 2, 1)
            filtered = json.loads(output.read_text())
            self.assertEqual([f["properties"]["OBJECTID"] for f in filtered["features"]], [1])
            self.assertEqual(result["heightLinkedFeatureCount"], 1)
            self.assertEqual(result["heightUnavailableFeatureCount"], 1)
            self.assertEqual(result["coverageClass"], "PARTIAL_HEIGHT_LINKAGE")
            self.assertFalse(result["publicationEligible"])
            self.assertFalse(result["engineeringUse"])
            self.assertFalse(result["regulatoryUse"])
            self.assertEqual(json.loads(receipt.read_text()), result)

    def test_rejects_unexpected_linked_count(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.geojson"
            source.write_text(json.dumps({"type": "FeatureCollection", "features": [feature(1)]}))
            with self.assertRaisesRegex(ValueError, "height-linked feature count"):
                filter_height_linked(source, root / "out.geojson", root / "coverage.json", 1, 2)

    def test_rejects_height_unit_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bad = feature(1)
            bad["properties"]["lidarHeightFt"] = 99.0
            source = root / "source.geojson"
            source.write_text(json.dumps({"type": "FeatureCollection", "features": [bad]}))
            with self.assertRaisesRegex(ValueError, "height units disagree"):
                filter_height_linked(source, root / "out.geojson", root / "coverage.json", 1, 1)

    def test_rejects_derived_feature_without_positive_height(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bad = feature(1, provenance="DERIVED", height_m=0.0)
            source = root / "source.geojson"
            source.write_text(json.dumps({"type": "FeatureCollection", "features": [bad]}))
            with self.assertRaisesRegex(ValueError, "finite positive source-derived height"):
                filter_height_linked(source, root / "out.geojson", root / "coverage.json", 1, 1)


if __name__ == "__main__":
    unittest.main()
