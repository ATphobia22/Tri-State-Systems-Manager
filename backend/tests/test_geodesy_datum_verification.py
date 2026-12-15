"""Unit tests for SHA-256 verified Tri-State station NAVD88/NGVD29 datums and FastAPI geodesy router."""
from __future__ import annotations

import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.v1.geodesy import router as geodesy_router
from backend.geodesy.datum_verification import get_station_datum_record, load_verified_station_datums

_app = FastAPI()
_app.include_router(geodesy_router)


class TestGeodesyDatumVerification(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(_app)

    def test_snapshot_sha256_and_13_stations(self) -> None:
        data = load_verified_station_datums()
        self.assertEqual(data["station_count"], 13)
        self.assertEqual(len(data["snapshot_sha256"]), 64)

    def test_fail_closed_on_ngvd29_only_and_missing_datum(self) -> None:
        louisville = get_station_datum_record("03294500")
        self.assertIsNotNone(louisville)
        self.assertEqual(louisville["datum_status"], "NGVD29_CONVERSION_REQUIRED")
        self.assertIsNone(louisville["verified_navd88_ft"])

        mcalpine_hw = get_station_datum_record("03293600")
        self.assertIsNotNone(mcalpine_hw)
        self.assertEqual(mcalpine_hw["datum_status"], "BLOCKED_GAGE_DATUM_ONLY")
        self.assertIsNone(mcalpine_hw["verified_navd88_ft"])

        new_harmony = get_station_datum_record("03378500")
        self.assertIsNotNone(new_harmony)
        self.assertEqual(new_harmony["datum_status"], "VERIFIED_NAVD88")
        self.assertAlmostEqual(new_harmony["verified_navd88_ft"], 352.71, places=2)

    def test_geodesy_api_returns_verified_datums(self) -> None:
        resp = self.client.get("/api/v1/geodesy/station-datums")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["vertical_datum_target"], "NAVD88")
        self.assertEqual(body["geoid_model"], "GEOID18")
        self.assertEqual(len(body["stations"]), 13)

    def test_geodesy_verify_rejects_invalid_site_id(self) -> None:
        resp = self.client.get("/api/v1/geodesy/station-datums/bad!id/verify")
        self.assertEqual(resp.status_code, 422)


if __name__ == "__main__":
    unittest.main()
