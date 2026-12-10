"""Tests for explicit LOD1-only mesh emission contract."""
from __future__ import annotations

import hashlib
import unittest

from extract_derived_heights_copc import canonical
from mark_lod1_prism_fallback import LOD1_NOTE, LodFallbackError, apply_lod1_fallback


def feature(oid: int) -> dict:
    return {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [0, 1], [1, 1], [0, 0]]]},
        "properties": {
            "igioObjectId": oid,
            "lidarHeightStatus": "OK",
            "heightProvenance": "DERIVED",
            "lidarHeightDatum": "NAVD88",
            "lidarHeightDatumVerified": True,
            "lidarHeightUnit": "ftUS",
            "lidarSourceVerticalDatumVerified": True,
            "lidarHeightFt": 20.0,
            "lidarHeightM": 6.096,
            "lidarSourceManifestSha256": "a" * 64,
            "heightIsSurveyAccuracy": False,
            "roofPlanes": [{"normal": [0.0, 0.0, 1.0], "d": -4.0, "inlier_count": 200}],
        },
    }


class Lod1FallbackTests(unittest.TestCase):
    def test_every_feature_is_explicitly_lod1_and_diagnostic_roof_planes_are_not_accepted(self) -> None:
        document = {"type": "FeatureCollection", "features": [feature(10), feature(20)]}
        digest = hashlib.sha256(canonical([10, 20])).hexdigest()
        result = apply_lod1_fallback(document, 2, digest)
        self.assertEqual(result["tsmLodEmissionContract"]["emittedLod"], 1)
        self.assertFalse(result["tsmLodEmissionContract"]["lod2RoofPlanesRendered"])
        for item in result["features"]:
            props = item["properties"]
            self.assertEqual(props["achievedLod"], 1)
            self.assertEqual(props["lodNote"], LOD1_NOTE)
            self.assertEqual(props["renderedGeometryClass"], "LOD1_PRISM")
            self.assertIn("roofPlaneDiagnostics", props)
            self.assertNotIn("roofPlanes", props)

    def test_unverified_vertical_datum_is_rejected(self) -> None:
        document = {"type": "FeatureCollection", "features": [feature(10)]}
        document["features"][0]["properties"]["lidarHeightDatumVerified"] = False
        digest = hashlib.sha256(canonical([10])).hexdigest()
        with self.assertRaises(LodFallbackError):
            apply_lod1_fallback(document, 1, digest)

    def test_source_id_mismatch_is_rejected(self) -> None:
        document = {"type": "FeatureCollection", "features": [feature(10)]}
        with self.assertRaises(LodFallbackError):
            apply_lod1_fallback(document, 1, "0" * 64)

    def test_incomplete_feature_inventory_is_rejected(self) -> None:
        document = {"type": "FeatureCollection", "features": [feature(10)]}
        digest = hashlib.sha256(canonical([10])).hexdigest()
        with self.assertRaises(LodFallbackError):
            apply_lod1_fallback(document, 2, digest)


if __name__ == "__main__":
    unittest.main()
