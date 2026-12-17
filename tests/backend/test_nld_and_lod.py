"""Unit tests for USACE NLD2 adapter and OGC CityJSON 2.0 LOD0-LOD4 converter."""
from __future__ import annotations

import os
import sys
import unittest
import urllib.error

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.adapters.nld_levee_adapter import normalize_nld_system, query_nld_systems
from backend.converters.lod_converter import LOD_SPECIFICATION_MATRIX, convert_building_to_cityjson


class TestNldLeveeAdapter(unittest.TestCase):
    def test_normalize_nld_system_labels_unverified_protection(self) -> None:
        rec = normalize_nld_system({
            "id": 12345,
            "name": "Mount Vernon Floodwall",
            "state": "in",
            "county": "Posey",
            "riverName": "Ohio River",
            "lengthInMiles": 2.4,
        })
        self.assertEqual(rec["system_id"], "12345")
        self.assertEqual(rec["state"], "IN")
        self.assertEqual(rec["epistemic_class"], "OBSERVED")
        self.assertEqual(rec["protection_status"], "UNVERIFIED_PROTECTION")
        self.assertAlmostEqual(rec["length_miles"], 2.4)

    def test_query_nld_systems_success_and_sha256(self) -> None:
        def fake_fetch(url: str, timeout_s: float) -> list[dict]:
            self.assertIn("state=IN", url)
            return [{"id": 99, "name": "Test Levee", "state": "IN"}]

        res = query_nld_systems(state="IN", county="Posey", fetcher=fake_fetch)
        self.assertEqual(res["status"], "OK")
        self.assertEqual(res["count"], 1)
        self.assertEqual(len(res["payload_sha256"]), 64)

    def test_query_nld_systems_unavailable_fails_safely(self) -> None:
        def fail_fetch(url: str, timeout_s: float) -> None:
            raise urllib.error.URLError("offline")

        res = query_nld_systems(state="KY", fetcher=fail_fetch)
        self.assertEqual(res["status"], "SOURCE_UNAVAILABLE")
        self.assertEqual(res["count"], 0)
        self.assertEqual(res["epistemic_class"], "UNAVAILABLE")

    def test_query_nld_systems_rejects_outside_tristate(self) -> None:
        with self.assertRaises(ValueError):
            query_nld_systems(state="CA")


class TestCityJsonLodConverter(unittest.TestCase):
    FOOTPRINT = [[0.0, 0.0], [40.0, 0.0], [40.0, 25.0], [0.0, 25.0]]

    def test_lod_matrix_covers_0_through_4(self) -> None:
        lods = [row["lod"] for row in LOD_SPECIFICATION_MATRIX]
        self.assertEqual(lods, ["0", "1", "2", "3", "4"])

    def test_lod0_footprint_allows_missing_height(self) -> None:
        doc = convert_building_to_cityjson("BLDG-0", self.FOOTPRINT, 360.0, None, target_lod="0")
        self.assertEqual(doc["type"], "CityJSON")
        self.assertEqual(doc["version"], "2.0")
        obj = doc["CityObjects"]["BLDG-0"]
        self.assertEqual(obj["geometry"][0]["type"], "MultiSurface")
        self.assertAlmostEqual(obj["attributes"]["footprintAreaSqFt"], 1000.0)
        self.assertIsNone(obj["attributes"]["roofHeightFt"])

    def test_lod1_requires_positive_height(self) -> None:
        with self.assertRaises(ValueError):
            convert_building_to_cityjson("BLDG-1", self.FOOTPRINT, 360.0, None, target_lod="1")

    def test_lod1_extrusion_volume_and_provenance(self) -> None:
        doc = convert_building_to_cityjson("BLDG-1", self.FOOTPRINT, 360.0, 20.0, target_lod="1")
        obj = doc["CityObjects"]["BLDG-1"]
        self.assertEqual(obj["geometry"][0]["type"], "Solid")
        self.assertAlmostEqual(obj["attributes"]["estimatedVolumeCuFt"], 20000.0)
        self.assertEqual(doc["metadata"]["verticalDatum"], "NAVD88")
        self.assertEqual(len(doc["metadata"]["payloadSha256"]), 64)

    def test_lod2_gable_adds_semantics_and_ridge_volume(self) -> None:
        doc = convert_building_to_cityjson(
            "BLDG-2", self.FOOTPRINT, 360.0, 20.0, target_lod="2", roof_type="gable"
        )
        geom = doc["CityObjects"]["BLDG-2"]["geometry"][0]
        self.assertIn("semantics", geom)
        surface_types = {s["type"] for s in geom["semantics"]["surfaces"]}
        self.assertEqual(surface_types, {"GroundSurface", "WallSurface", "RoofSurface"})
        self.assertGreater(doc["CityObjects"]["BLDG-2"]["attributes"]["estimatedVolumeCuFt"], 20000.0)


if __name__ == "__main__":
    unittest.main()
