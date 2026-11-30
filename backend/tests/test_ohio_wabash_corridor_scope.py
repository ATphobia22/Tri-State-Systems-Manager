#!/usr/bin/env python3
"""Isolated synthetic-fixture tests for Ohio/Wabash county scope derivation."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from shapely.geometry import LineString, box, mapping

from scripts.geo.derive_ohio_wabash_county_scope import derive_scope


class RiverCorridorScopeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.rivers = self.root / "mainstems.geojson"
        self.counties = self.root / "counties.geojson"
        self.river_manifest = self.root / "river-manifest.json"
        self.county_manifest = self.root / "county-manifest.json"
        self.rivers.write_text(json.dumps({
            "type": "FeatureCollection",
            "features": [
                {"type": "Feature", "properties": {"river_name": "Ohio River", "source_feature_id": "OH-1", "source_class": "NHD_LEGACY", "source_evidence_id": "3DHP-WORKUNIT-LEGACY"},
                 "geometry": mapping(LineString([(0, 0), (1, 0)]))},
                {"type": "Feature", "properties": {"river_name": "Wabash River", "source_feature_id": "WA-1", "source_class": "NHD_LEGACY", "source_evidence_id": "3DHP-WORKUNIT-LEGACY"},
                 "geometry": mapping(LineString([(0, 1), (1, 1)]))},
                {"type": "Feature", "properties": {"river_name": "Other Creek", "source_feature_id": "OT-1", "source_class": "NHD_LEGACY", "source_evidence_id": "3DHP-WORKUNIT-LEGACY"},
                 "geometry": mapping(LineString([(0, 2), (1, 2)]))},
            ]
        }), encoding="utf-8")
        self.counties.write_text(json.dumps({
            "type": "FeatureCollection",
            "features": [
                {"type": "Feature", "properties": {"GEOID": "18129", "STATEFP": "18", "NAME": "Posey"},
                 "geometry": mapping(box(0.2, -0.2, 0.8, 0.2))},
                {"type": "Feature", "properties": {"GEOID": "17193", "STATEFP": "17", "NAME": "White"},
                 "geometry": mapping(box(0.2, 0.8, 0.8, 1.2))},
                {"type": "Feature", "properties": {"GEOID": "21101", "STATEFP": "21", "NAME": "Henderson"},
                 "geometry": mapping(box(2, 2, 3, 3))},
                {"type": "Feature", "properties": {"GEOID": "39001", "STATEFP": "39", "NAME": "Adams"},
                 "geometry": mapping(box(0, -1, 1, 1))},
            ]
        }), encoding="utf-8")
        self.write_manifest(self.river_manifest, "USGS", "3DHP-2026-mainstem", self.rivers)
        self.write_manifest(self.county_manifest, "US_CENSUS_BUREAU", "TIGER-2026-counties", self.counties)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def write_manifest(path, authority, dataset_id, data_path):
        path.write_text(json.dumps({
            "authority": authority,
            "dataset_id": dataset_id,
            "source_uri": "https://example.gov/source",
            "publication_date": "2026-05-14",
            "retrieved_at": "2026-11-29T00:00:00Z",
            "horizontal_crs": "EPSG:4326",
            "sha256": hashlib.sha256(data_path.read_bytes()).hexdigest(),
            "license": "public-domain",
        }), encoding="utf-8")

    def test_selects_only_exact_intersecting_in_il_ky_counties(self):
        result = derive_scope(self.rivers, self.river_manifest, self.counties, self.county_manifest)
        self.assertEqual([x["geoid"] for x in result["counties"]], ["17193", "18129"])
        self.assertEqual(result["county_count"], 2)
        self.assertEqual(result["source_evidence"]["river_source_class_counts"]["Ohio River"]["NHD_LEGACY"], 1)
        self.assertEqual(result["source_evidence"]["river_source_class_counts"]["Wabash River"]["NHD_LEGACY"], 1)
        self.assertFalse(result["publication_eligible"])
        self.assertFalse(result["engineering_use"])
        self.assertFalse(result["regulatory_use"])

    def test_rejects_source_checksum_mismatch(self):
        self.rivers.write_text(self.rivers.read_text() + " ", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            derive_scope(self.rivers, self.river_manifest, self.counties, self.county_manifest)

    def test_rejects_missing_wabash_mainstem(self):
        data = json.loads(self.rivers.read_text())
        data["features"] = [f for f in data["features"] if f["properties"]["river_name"] != "Wabash River"]
        self.rivers.write_text(json.dumps(data), encoding="utf-8")
        self.write_manifest(self.river_manifest, "USGS", "3DHP-2026-mainstem", self.rivers)
        with self.assertRaisesRegex(ValueError, "missing required rivers"):
            derive_scope(self.rivers, self.river_manifest, self.counties, self.county_manifest)

    def test_rejects_non_2026_boundary_vintage(self):
        self.write_manifest(self.county_manifest, "US_CENSUS_BUREAU", "TIGER-2025-counties", self.counties)
        with self.assertRaisesRegex(ValueError, "2026 TIGER/Line"):
            derive_scope(self.rivers, self.river_manifest, self.counties, self.county_manifest)

    def test_rejects_duplicate_county_geoids(self):
        data = json.loads(self.counties.read_text())
        data["features"].append(data["features"][0])
        self.counties.write_text(json.dumps(data), encoding="utf-8")
        self.write_manifest(self.county_manifest, "US_CENSUS_BUREAU", "TIGER-2026-counties", self.counties)
        with self.assertRaisesRegex(ValueError, "duplicate county GEOID"):
            derive_scope(self.rivers, self.river_manifest, self.counties, self.county_manifest)


if __name__ == "__main__":
    unittest.main()
