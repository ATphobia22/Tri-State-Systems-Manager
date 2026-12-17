"""Unit tests for Indiana DNR Best Available Floodplain adapter."""
from __future__ import annotations

import os
import sys
import unittest
import urllib.error

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.adapters.indiana_dnr_best_available import (
    classify_idnr_source,
    query_idnr_best_available_bbox,
)


class TestIndianaDnrAdapter(unittest.TestCase):
    def test_classify_idnr_source(self) -> None:
        self.assertEqual(classify_idnr_source("NFHL"), "FEMA_NFHL_REFERENCE")
        self.assertEqual(classify_idnr_source("IDNR_MR"), "STATE_BEST_AVAILABLE_PLANNING_ONLY")
        self.assertEqual(classify_idnr_source("IDNR_ZONEA"), "STATE_BEST_AVAILABLE_PLANNING_ONLY")
        self.assertEqual(classify_idnr_source(None), "UNVERIFIED_SOURCE")

    def test_bbox_query_enriches_authority_class(self) -> None:
        def fake_fetch(url: str, timeout_s: float) -> dict:
            self.assertIn("f=geojson", url)
            self.assertIn("inSR=4326", url)
            return {
                "type": "FeatureCollection",
                "features": [
                    {"type": "Feature", "properties": {"source_dnr": "IDNR_MR", "fld_zone": "AE"}, "geometry": None},
                    {"type": "Feature", "properties": {"source_dnr": "NFHL", "fld_zone": "AE"}, "geometry": None},
                ],
            }

        res = query_idnr_best_available_bbox(-87.95, 37.90, -87.85, 37.96, fetcher=fake_fetch)
        self.assertEqual(res["status"], "OK")
        self.assertEqual(res["count"], 2)
        self.assertEqual(res["features"][0]["properties"]["tsm_authority_class"], "STATE_BEST_AVAILABLE_PLANNING_ONLY")
        self.assertEqual(res["features"][1]["properties"]["tsm_authority_class"], "FEMA_NFHL_REFERENCE")
        self.assertEqual(len(res["payload_sha256"]), 64)

    def test_bbox_invalid_order_raises(self) -> None:
        with self.assertRaises(ValueError):
            query_idnr_best_available_bbox(-87.0, 38.0, -88.0, 37.0)

    def test_offline_returns_source_unavailable(self) -> None:
        def fail(url: str, timeout_s: float) -> None:
            raise urllib.error.URLError("down")

        res = query_idnr_best_available_bbox(-87.95, 37.90, -87.85, 37.96, fetcher=fail)
        self.assertEqual(res["status"], "SOURCE_UNAVAILABLE")
        self.assertEqual(res["count"], 0)


if __name__ == "__main__":
    unittest.main()
