"""FastAPI router for TSM 2D hydraulic, hydrologic, and geotechnical solvers."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.solvers.geotech import calculate_bishop_factor_of_safety
from backend.solvers.hydraulic_2d import (
    MODEL_VERSION,
    compute_scs_runoff,
    detect_available_solvers,
    run_diffusion_wave_2d,
    run_itzi_cli_solver,
)

router = APIRouter(prefix="/api/v1/solvers", tags=["solvers"])

MAX_GRID_CELLS = 65_536  # 256 x 256 cap per synchronous API call


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _sha256_canonical(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class GridSpec(BaseModel):
    nx: int = Field(ge=1, le=256)
    ny: int = Field(ge=1, le=256)
    dx_ft: float = Field(gt=0.0)
    manning_n: float = Field(gt=0.0)
    elevation_ft: list[list[float]]
    initial_depth_ft: list[list[float]] | None = None


class RainfallSpec(BaseModel):
    curve_number: float = Field(gt=0.0, le=100.0)
    watershed_area_sq_mi: float = Field(gt=0.0)
    time_hrs: list[float] = Field(min_length=1)
    intensity_in_per_hr: list[float] = Field(min_length=1)


class AlertThresholdsSpec(BaseModel):
    max_depth_ft: float | None = Field(default=None, ge=0.0)
    flooded_cell_count: int | None = Field(default=None, ge=0)
    peak_discharge_cfs: float | None = Field(default=None, ge=0.0)


class Scenario2DRunRequest(BaseModel):
    name: str = Field(min_length=1, max_length=256)
    engine: Literal["tsm-diffusion-2d", "itzi-2d-cli"] = "tsm-diffusion-2d"
    horizontal_crs: Literal["EPSG:2966", "EPSG:26916"] = "EPSG:2966"
    vertical_datum: Literal["NAVD88"] = "NAVD88"
    geoid_model: Literal["GEOID18"] = "GEOID18"
    duration_hrs: float = Field(gt=0.0, le=240.0)
    dt_sec: float = Field(gt=0.0, le=3600.0)
    grid: GridSpec
    rainfall: RainfallSpec | None = None
    rainfall_in_per_hr: float | None = Field(default=None, ge=0.0)
    alert_thresholds: AlertThresholdsSpec = Field(default_factory=AlertThresholdsSpec)
    itzi_config_text: str | None = None


class BishopGeotechRequest(BaseModel):
    cohesion_kpa: float = Field(ge=0.0)
    friction_angle_deg: float = Field(ge=0.0, lt=90.0)
    slice_weights_kn: list[float] = Field(min_length=1)
    slice_widths_m: list[float] = Field(min_length=1)
    alpha_angles_deg: list[float] = Field(min_length=1)
    pore_pressure_kpa: list[float] = Field(min_length=1)
    fos_threshold: float = Field(default=1.20, gt=0.0)


@router.get("/catalog")
def get_solvers_catalog() -> dict[str, Any]:
    """Return all available open-source / public-domain solvers and their runtime status."""
    solvers = detect_available_solvers()
    return {
        "ok": True,
        "solvers": solvers,
        "horizontal_crs_supported": ["EPSG:2966", "EPSG:26916"],
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID18",
        "authority_class": "MODEL_OUTPUT",
        "human_review_required": True,
    }


@router.post("/2d/run")
def run_2d_scenario(req: Scenario2DRunRequest) -> dict[str, Any]:
    """Execute coupled SCS-CN hydrology + 2D diffusive-wave hydraulics (or Itzi CLI)."""
    if req.grid.nx * req.grid.ny > MAX_GRID_CELLS:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "GRID_CELL_BUDGET_EXCEEDED",
                "detail": f"Grid cell count {req.grid.nx * req.grid.ny} exceeds {MAX_GRID_CELLS}.",
            },
        )
    if len(req.grid.elevation_ft) != req.grid.ny or any(
        len(row) != req.grid.nx for row in req.grid.elevation_ft
    ):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "GRID_SHAPE_MISMATCH",
                "detail": f"elevation_ft must have shape ({req.grid.ny}, {req.grid.nx}).",
            },
        )

    if req.engine == "itzi-2d-cli":
        if not req.itzi_config_text or not req.itzi_config_text.strip():
            raise HTTPException(
                status_code=422,
                detail={"code": "ITZI_CONFIG_REQUIRED", "detail": "itzi_config_text is required for itzi-2d-cli."},
            )
        try:
            itzi_result = run_itzi_cli_solver(config_text=req.itzi_config_text)
        except RuntimeError as exc:
            raise HTTPException(
                status_code=503,
                detail={"code": "ITZI_SOLVER_UNAVAILABLE", "detail": str(exc)},
            ) from exc
        evidence_sha256 = _sha256_canonical(itzi_result)
        return {
            "ok": True,
            "name": req.name,
            "engine": "itzi-2d-cli",
            "inundation": itzi_result,
            "alerts": [],
            "evidence_sha256": evidence_sha256,
            "executed_at": _utc_now_iso(),
            "authority_class": "MODEL_OUTPUT",
            "label": "MODELED + DERIVED",
            "human_review_required": True,
        }

    runoff: dict[str, Any] | None = None
    effective_rainfall_in_hr = req.rainfall_in_per_hr or 0.0
    try:
        if req.rainfall is not None:
            runoff = compute_scs_runoff(
                curve_number=req.rainfall.curve_number,
                watershed_area_sq_mi=req.rainfall.watershed_area_sq_mi,
                rainfall_time_hrs=req.rainfall.time_hrs,
                rainfall_intensity_in_per_hr=req.rainfall.intensity_in_per_hr,
            )
            effective_rainfall_in_hr = max(0.0, runoff["total_runoff_inches"]) / req.duration_hrs

        inundation = run_diffusion_wave_2d(
            elevation_ft=req.grid.elevation_ft,
            dx_ft=req.grid.dx_ft,
            manning_n=req.grid.manning_n,
            duration_hrs=req.duration_hrs,
            dt_sec=req.dt_sec,
            initial_depth_ft=req.grid.initial_depth_ft,
            rainfall_in_per_hr=effective_rainfall_in_hr,
            horizontal_crs=req.horizontal_crs,
            vertical_datum=req.vertical_datum,
            geoid_model=req.geoid_model,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "SOLVER_INPUT_INVALID", "detail": str(exc)},
        ) from exc

    evaluated_at = _utc_now_iso()
    alerts: list[dict[str, Any]] = []
    if req.alert_thresholds.max_depth_ft is not None:
        obs = inundation["max_depth_ft"]
        alerts.append({
            "rule_id": "max-depth-ft",
            "metric": "maxDepthFt",
            "threshold": req.alert_thresholds.max_depth_ft,
            "observed": obs,
            "triggered": obs >= req.alert_thresholds.max_depth_ft,
            "evaluated_at": evaluated_at,
        })
    if req.alert_thresholds.flooded_cell_count is not None:
        obs = inundation["flooded_cell_count"]
        alerts.append({
            "rule_id": "flooded-cells",
            "metric": "floodedCellCount",
            "threshold": req.alert_thresholds.flooded_cell_count,
            "observed": obs,
            "triggered": obs >= req.alert_thresholds.flooded_cell_count,
            "evaluated_at": evaluated_at,
        })
    if req.alert_thresholds.peak_discharge_cfs is not None:
        obs_q = runoff["peak_discharge_cfs"] if runoff is not None else None
        alerts.append({
            "rule_id": "peak-discharge-cfs",
            "metric": "peakDischargeCfs",
            "threshold": req.alert_thresholds.peak_discharge_cfs,
            "observed": obs_q,
            "triggered": "unknown" if obs_q is None else obs_q >= req.alert_thresholds.peak_discharge_cfs,
            "evaluated_at": evaluated_at,
        })

    result_body = {
        "name": req.name,
        "engine": MODEL_VERSION,
        "runoff": runoff,
        "inundation": inundation,
        "alerts": alerts,
    }
    evidence_sha256 = _sha256_canonical(result_body)
    return {
        "ok": True,
        **result_body,
        "evidence_sha256": evidence_sha256,
        "executed_at": evaluated_at,
        "authority_class": "MODEL_OUTPUT",
        "label": "MODELED + DERIVED",
        "human_review_required": True,
        "is_simulation_demo": False,
        "disclaimer": (
            "Modeled 2D diffusive-wave engineering estimate only. Not a regulatory "
            "FEMA determination or warning product. Human review remains final."
        ),
    }


@router.post("/geotech/bishop")
def run_bishop_slope(req: BishopGeotechRequest) -> dict[str, Any]:
    """Run Bishop simplified-method slope stability check for levee/bank slices."""
    try:
        result = calculate_bishop_factor_of_safety(
            cohesion_kpa=req.cohesion_kpa,
            friction_angle_deg=req.friction_angle_deg,
            slice_weights_kn=req.slice_weights_kn,
            slice_widths_m=req.slice_widths_m,
            alpha_angles_deg=req.alpha_angles_deg,
            pore_pressure_kpa=req.pore_pressure_kpa,
            fos_threshold=req.fos_threshold,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "GEOTECH_INPUT_INVALID", "detail": str(exc)},
        ) from exc
    return {
        "ok": True,
        **result,
        "authority_class": "MODEL_OUTPUT",
        "human_review_required": True,
    }


class HecRasInspectRequest(BaseModel):
    project_hdf_relative_path: str = Field(min_length=1, max_length=512)


@router.post("/hecras/inspect")
def inspect_hecras_hdf(req: HecRasInspectRequest) -> dict[str, Any]:
    """Inspect an operator-supplied HEC-RAS .hdf result file inside the workspace (fail-closed, no synthetic fallback)."""
    from backend.api.v1.errors import HydraulicSolverError
    from backend.api.v1.hecras_solver import inspect_hecras_2d_output

    repo_root = Path(os.environ.get("TSM_REPO_ROOT", Path(__file__).resolve().parents[3])).resolve()
    candidate = (repo_root / req.project_hdf_relative_path).resolve()
    if candidate != repo_root and repo_root not in candidate.parents:
        raise HTTPException(
            status_code=400,
            detail={"code": "PATH_ESCAPE_BLOCKED", "detail": "Path must stay within repository workspace."},
        )
    if not candidate.exists() or not candidate.is_file():
        raise HTTPException(
            status_code=404,
            detail={"code": "HECRAS_HDF_NOT_FOUND", "detail": "Supplied HEC-RAS .hdf artifact does not exist."},
        )
    try:
        return {"ok": True, **inspect_hecras_2d_output(candidate)}
    except (HydraulicSolverError, OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "HECRAS_INSPECT_FAILED", "detail": str(exc)},
        ) from exc
