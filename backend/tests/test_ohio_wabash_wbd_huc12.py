#!/usr/bin/env python3
"""Synthetic fixture tests for WBD HUC12 upstream closure."""
import unittest
from shapely.geometry import LineString, box, mapping

from scripts.geo.acquire_ohio_wabash_wbd_huc12 import build_upstream_corridor


def huc(code, downstream, polygon, name=None):
    return {
        "type": "Feature",
        "properties": {
            "huc12": code, "tohuc": downstream, "tnmid": "TNMID-" + code,
            "name": name or ("HUC " + code), "hutype": "S", "humod": None,
            "states": "IN", "areasqkm": 10.0, "noncontributingareasqkm": 0.0,
            "globalid": "{" + code + "}", "loaddate": 1790000000000,
        },
        "geometry": mapping(polygon),
    }


def mainstem(name, source_id, line):
    return {
        "type": "Feature",
        "properties": {
            "river_name": name, "source_feature_id": source_id,
            "source_class": "NHD_LEGACY", "source_evidence_id": "TEST-NHD-SOURCE",
        },
        "geometry": mapping(line),
    }


class WbdHuc12CorridorTests(unittest.TestCase):
    def test_exact_mainstem_seed_and_transitive_upstream_closure(self):
        features = [
            huc("000000000001", "000000000002", box(0, 0, 1, 1)),
            huc("000000000002", "000000000003", box(1, 0, 2, 1)),
            huc("000000000003", "000000000000", box(2, 0, 3, 1)),
            huc("000000000004", "000000000000", box(10, 10, 11, 11)),
        ]
        lines = [
            mainstem("Ohio River", "OH-1", LineString([(1.2, 0.2), (1.8, 0.2)])),
            mainstem("Wabash River", "WA-1", LineString([(2.2, 0.2), (2.8, 0.2)])),
        ]
        result = build_upstream_corridor(features, lines)
        self.assertEqual(result["mainstem_seed_huc12"], ["000000000002", "000000000003"])
        self.assertEqual(result["selected_huc12_count"], 3)
        by_huc = {item["properties"]["HUC12"]: item for item in result["selected_huc12"]}
        self.assertEqual(by_huc["000000000001"]["properties"]["corridor_relation"], "UPSTREAM_DRAINAGE_TO_MAINSTEM")
        self.assertNotIn("000000000004", by_huc)

    def test_rejects_duplicate_huc12(self):
        feature = huc("000000000001", "000000000000", box(0, 0, 1, 1))
        with self.assertRaisesRegex(ValueError, "duplicate WBD HUC12"):
            build_upstream_corridor([feature, feature], [
                mainstem("Ohio River", "OH-1", LineString([(0.1, 0.1), (0.9, 0.9)])),
                mainstem("Wabash River", "WA-1", LineString([(0.1, 0.2), (0.9, 0.2)])),
            ])

    def test_rejects_cycles_in_tohuc_network(self):
        features = [
            huc("000000000001", "000000000002", box(0, 0, 1, 1)),
            huc("000000000002", "000000000001", box(1, 0, 2, 1)),
        ]
        lines = [
            mainstem("Ohio River", "OH-1", LineString([(0.1, 0.1), (0.9, 0.9)])),
            mainstem("Wabash River", "WA-1", LineString([(1.1, 0.1), (1.9, 0.9)])),
        ]
        with self.assertRaisesRegex(ValueError, "cycle detected"):
            build_upstream_corridor(features, lines)


if __name__ == "__main__":
    unittest.main()
