"""Unit and FastAPI integration tests for the 2D hydraulic, SCS-CN, and geotech solvers."""
from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from fastapi import FastAPI
from backend.api.v1.solver_2d import router as solver_2d_router

try:
    from backend.app.main import app
except ModuleNotFoundError:
    app = FastAPI()
    app.include_router(solver_2d_router)
from backend.solvers.hydraulic_2d import compute_scs_runoff, run_diffusion_wave_2d


class TestSolver2DApi(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_catalog_lists_open_source_solvers(self) -> None:
        resp = self.client.get("/api/v1/solvers/catalog")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["ok"])
        ids = {s["id"] for s in body["solvers"]}
        self.assertIn("tsm-diffusion-2d", ids)
        self.assertIn("itzi-2d-cli", ids)
        self.assertIn("hec-hms-4.15-muskingum", ids)
        self.assertIn("hec-ras-hdf5-inspector", ids)
        self.assertIn("bishop-slope-stability", ids)
        self.assertEqual(body["vertical_datum"], "NAVD88")
        self.assertEqual(body["geoid_model"], "GEOID18")

    def test_scs_runoff_and_diffusion_2d_conservation(self) -> None:
        runoff = compute_scs_runoff(
            curve_number=85.0,
            watershed_area_sq_mi=1.5,
            rainfall_time_hrs=[0.0, 0.5, 1.0, 1.5],
            rainfall_intensity_in_per_hr=[1.0, 2.5, 1.5, 0.0],
        )
        self.assertGreater(runoff["total_runoff_inches"], 0.0)
        self.assertGreater(runoff["peak_discharge_cfs"], 0.0)

        elev = [
            [365.0, 363.0, 363.0, 365.0],
            [365.0, 362.0, 362.0, 365.0],
            [365.0, 361.5, 361.5, 365.0],
            [365.0, 361.0, 361.0, 365.0],
        ]
        out = run_diffusion_wave_2d(
            elevation_ft=elev,
            dx_ft=100.0,
            manning_n=0.045,
            duration_hrs=1.0,
            dt_sec=15.0,
            rainfall_in_per_hr=runoff["total_runoff_inches"],
            horizontal_crs="EPSG:2966",
            vertical_datum="NAVD88",
        )
        self.assertEqual(out["authority_class"], "MODEL_OUTPUT")
        self.assertEqual(out["label"], "MODELED + DERIVED")
        self.assertTrue(out["human_review_required"])
        self.assertFalse(out["is_simulation_demo"])
        self.assertGreater(out["max_depth_ft"], 0.0)
        self.assertGreater(out["flooded_cell_count"], 0)
        self.assertEqual(len(out["input_sha256"]), 64)

    def test_api_2d_run_returns_evidence_and_alerts(self) -> None:
        payload = {
            "name": "posey-creek-test",
            "engine": "tsm-diffusion-2d",
            "horizontal_crs": "EPSG:2966",
            "vertical_datum": "NAVD88",
            "geoid_model": "GEOID18",
            "duration_hrs": 1.0,
            "dt_sec": 20.0,
            "grid": {
                "nx": 4,
                "ny": 4,
                "dx_ft": 100.0,
                "manning_n": 0.045,
                "elevation_ft": [
                    [364.0, 362.0, 362.0, 364.0],
                    [363.5, 361.5, 361.5, 363.5],
                    [363.0, 361.0, 361.0, 363.0],
                    [362.5, 360.5, 360.5, 362.5],
                ],
            },
            "rainfall": {
                "curve_number": 86.0,
                "watershed_area_sq_mi": 1.2,
                "time_hrs": [0.0, 0.5, 1.0],
                "intensity_in_per_hr": [2.0, 3.0, 0.0],
            },
            "alert_thresholds": {
                "max_depth_ft": 0.05,
                "flooded_cell_count": 4,
                "peak_discharge_cfs": 50.0,
            },
        }
        resp = self.client.post("/api/v1/solvers/2d/run", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["evidence_sha256"]), 64)
        self.assertEqual(len(data["alerts"]), 3)
        self.assertEqual(data["authority_class"], "MODEL_OUTPUT")

    def test_cfl_violation_fails_closed(self) -> None:
        payload = {
            "name": "cfl-fail-test",
            "engine": "tsm-diffusion-2d",
            "horizontal_crs": "EPSG:2966",
            "vertical_datum": "NAVD88",
            "geoid_model": "GEOID18",
            "duration_hrs": 1.0,
            "dt_sec": 3000.0,
            "grid": {
                "nx": 2,
                "ny": 2,
                "dx_ft": 10.0,
                "manning_n": 0.02,
                "elevation_ft": [[365.0, 360.0], [365.0, 360.0]],
                "initial_depth_ft": [[2.0, 0.0], [2.0, 0.0]],
            },
        }
        resp = self.client.post("/api/v1/solvers/2d/run", json=payload)
        self.assertEqual(resp.status_code, 422)

    def test_bishop_geotech_endpoint(self) -> None:
        payload = {
            "cohesion_kpa": 12.0,
            "friction_angle_deg": 28.0,
            "slice_weights_kn": [120.0, 180.0, 140.0],
            "slice_widths_m": [2.0, 2.0, 2.0],
            "alpha_angles_deg": [12.0, 22.0, 30.0],
            "pore_pressure_kpa": [10.0, 15.0, 12.0],
        }
        resp = self.client.post("/api/v1/solvers/geotech/bishop", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["ok"])
        self.assertGreater(data["factor_of_safety"], 0.0)


    def test_hecras_inspect_fails_closed_on_missing_and_traversal(self) -> None:
        resp_trav = self.client.post(
            "/api/v1/solvers/hecras/inspect",
            json={"project_hdf_relative_path": "../../../etc/passwd"},
        )
        self.assertEqual(resp_trav.status_code, 400)

        resp_missing = self.client.post(
            "/api/v1/solvers/hecras/inspect",
            json={"project_hdf_relative_path": "data/does-not-exist.p01.hdf"},
        )
        self.assertEqual(resp_missing.status_code, 404)

if __name__ == "__main__":
    unittest.main()
