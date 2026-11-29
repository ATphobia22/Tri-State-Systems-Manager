#!/usr/bin/env python3
"""Regression tests for honest, resilient hydrology stage reporting."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
FLOODING_DIR = REPO_ROOT / "scripts" / "flood-forecasting"
sys.path.insert(0, str(FLOODING_DIR))


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module at {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


RAS2FIM = _load_module("tsm_ras2fim_tristate_test", FLOODING_DIR / "ras2fim_tristate.py")
RUN_ALL = _load_module("tsm_flood_forecast_run_all_test", FLOODING_DIR / "run_all.py")


class Ras2FimResilientTests(unittest.TestCase):
    def test_generator_reports_unavailable_without_creating_output(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tsm-ras2fim-test-") as temp:
            output = Path(temp) / "inundation-output"
            status = RAS2FIM.generate_inundation_library("candidate.prj", [1000.0], output)
            self.assertEqual(status["status"], "unavailable")
            self.assertIn("does not execute HEC-RAS", status["reason"])
            self.assertIn("No model run was performed", status["reason"])
            self.assertFalse(output.exists(), "an unavailable solver must not create an output directory")

    def test_cli_model_generation_reports_unavailable_and_returns_success(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tsm-ras2fim-test-") as temp:
            RAS2FIM.OUT_DIR = Path(temp) / "ras2fim-output"
            stdout = io.StringIO()
            with mock.patch.object(
                sys,
                "argv",
                ["ras2fim_tristate.py", "--ras-project", "candidate.prj", "--flows", "1000,5000"],
            ), redirect_stdout(stdout):
                RAS2FIM.main()  # resilient: must not raise SystemExit, never blocking
            self.assertIn("UNAVAILABLE", stdout.getvalue())
            self.assertIn("Inundation generation is not implemented", stdout.getvalue())
            self.assertIn("No model run was performed", stdout.getvalue())
            self.assertFalse(RAS2FIM.OUT_DIR.exists())

    def test_cli_requires_project_and_flows_together(self) -> None:
        stderr = io.StringIO()
        with mock.patch.object(sys, "argv", ["ras2fim_tristate.py", "--ras-project", "candidate.prj"]), redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as exc:
                RAS2FIM.main()
        self.assertEqual(exc.exception.code, 2)
        self.assertIn("--ras-project and --flows must be supplied together", stderr.getvalue())

    def test_cli_rejects_non_finite_discharge_before_any_run(self) -> None:
        stderr = io.StringIO()
        with mock.patch.object(
            sys,
            "argv",
            ["ras2fim_tristate.py", "--ras-project", "candidate.prj", "--flows", "1000,NaN"],
        ), redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as exc:
                RAS2FIM.main()
        self.assertEqual(exc.exception.code, 2)
        self.assertIn("finite, non-negative discharges", stderr.getvalue())

    def test_rating_curve_remains_blocked_without_solver_execution(self) -> None:
        """A catalog entry must never be mistaken for executed hydraulic results."""
        manifest = RUN_ALL.run_chain("contract-rating-not-executed")
        self.assertEqual(manifest["steps"]["ras2fim"]["status"], "BLOCKED")
        self.assertIn("generation is not implemented", manifest["steps"]["ras2fim"]["reason"])
        self.assertNotIn(
            "SUCCESS", [record["status"] for record in manifest["steps"].values()]
        )

    def test_hydromt_sfinCS_is_blocked_until_real_solver_execution(self) -> None:
        """A configured adapter is not a completed or ready hydraulic simulation."""
        manifest = RUN_ALL.run_chain("contract-hydromt-not-executed")
        self.assertEqual(manifest["steps"]["HydroMT_SFINCS"]["status"], "BLOCKED")
        self.assertIn("No solver execution was performed", manifest["steps"]["HydroMT_SFINCS"]["reason"])
        self.assertNotIn("SUCCESS", [record["status"] for record in manifest["steps"].values()])

    def test_forecast_and_hydrofabric_are_queued_not_executed(self) -> None:
        """Queued adapters cannot be reported as actual predictions or observations."""
        manifest = RUN_ALL.run_chain("contract-no-forecast-executed")
        self.assertEqual(manifest["execution_status"], "PLANNING_ONLY")
        self.assertIs(manifest["solver_execution_performed"], False)
        self.assertTrue(all("backend" not in record for record in manifest["steps"].values()))
        self.assertEqual(manifest["steps"]["GEOGLOWS_v2"]["status"], "QUEUED")
        self.assertEqual(manifest["steps"]["OpenHydroNet"]["status"], "QUEUED")
        self.assertEqual(manifest["steps"]["TimesFM_3.0"]["status"], "QUEUED")
        self.assertEqual(manifest["openmi"], "RETIRED")
        self.assertIn("Human-Authority-Final", manifest["adr004"])
        self.assertRegex(manifest["inputs_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(manifest["manifest_sha256"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
