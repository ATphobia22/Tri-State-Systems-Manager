"""Deterministic 2D diffusive-wave overland-flow & SCS-CN hydrology solver.

Also provides solver catalog discovery for Itzi (GRASS/CLI), HEC-HMS 4.15,
HEC-RAS HDF5 inspection, and Bishop slope stability so the TSM console can
inspect and dispatch available open-source / public-domain engines.

All outputs are labeled MODEL_OUTPUT / MODELED + DERIVED with human_review_required=True.
No synthetic HEC-RAS or regulatory FEMA determinations are ever produced.
"""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Literal, Sequence

import numpy as np

MODEL_VERSION = "tsm-diffusion-2d-v1.0.0"
SCS_MODEL_VERSION = "tsm-scs-cn-v1.0.0"
SLOPE_FLOOR = 1e-12
IN_PER_HR_PER_SQMI_TO_CFS = 645.33
VALID_HORIZONTAL_CRS = {"EPSG:2966", "EPSG:26916"}


def _canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def detect_available_solvers() -> list[dict[str, Any]]:
    """Discover installed local/backend hydraulic, hydrologic, and geotech solvers."""
    itzi_bin = shutil.which("itzi")
    grass_bin = shutil.which("grass")
    try:
        import h5py  # noqa: F401
        h5py_available = True
    except ImportError:
        h5py_available = False

    return [
        {
            "id": "tsm-diffusion-2d",
            "name": "TSM 2D Diffusive-Wave + SCS-CN",
            "category": "2d-hydraulics",
            "available": True,
            "license": "MIT",
            "authority_class": "MODEL_OUTPUT",
            "description": "Explicit finite-difference Manning diffusive-wave 2D overland flow with CFL stability gate and USDA TR-55 SCS-CN runoff.",
        },
        {
            "id": "itzi-2d-cli",
            "name": "Itzi 2D Shallow-Water (GRASS GIS)",
            "category": "2d-hydraulics",
            "available": bool(itzi_bin and grass_bin),
            "binary_path": itzi_bin,
            "license": "GPL-3.0-or-later",
            "authority_class": "MODEL_OUTPUT",
            "description": "External 2D dynamic/diffusive shallow-water CLI solver (requires `itzi` and `grass` binaries on PATH).",
        },
        {
            "id": "hec-hms-4.15-muskingum",
            "name": "HEC-HMS 4.15 / SCS-CN + Muskingum-Cunge",
            "category": "1d-hydrology",
            "available": True,
            "license": "USACE Public Domain",
            "authority_class": "MODEL_OUTPUT",
            "description": "USDA TR-55 SCS Curve Number excess rainfall + Muskingum-Cunge channel routing handoff.",
        },
        {
            "id": "hec-ras-hdf5-inspector",
            "name": "HEC-RAS 2D HDF5 Result Inspector",
            "category": "2d-hydraulics-hdf5",
            "available": h5py_available,
            "license": "USACE Public Domain / MIT Wrapper",
            "authority_class": "MODEL_OUTPUT",
            "description": "Fail-closed HDF5 reader for operator-supplied HEC-RAS .pXX.hdf unsteady/2D output files (never fabricates synthetic results).",
        },
        {
            "id": "bishop-slope-stability",
            "name": "Bishop Simplified Slope Stability",
            "category": "geotechnical",
            "available": True,
            "license": "MIT",
            "authority_class": "MODEL_OUTPUT",
            "description": "Deterministic Bishop simplified-method Factor of Safety solver for levee and riverbank slices.",
        },
    ]


def compute_scs_runoff(
    curve_number: float,
    watershed_area_sq_mi: float,
    rainfall_time_hrs: Sequence[float],
    rainfall_intensity_in_per_hr: Sequence[float],
) -> dict[str, Any]:
    """Compute USDA TR-55 SCS Curve Number cumulative runoff and hydrograph."""
    if not math.isfinite(curve_number) or not (0.0 < curve_number <= 100.0):
        raise ValueError(f"curve_number must be in (0, 100], got {curve_number}")
    if not math.isfinite(watershed_area_sq_mi) or watershed_area_sq_mi <= 0.0:
        raise ValueError(f"watershed_area_sq_mi must be > 0, got {watershed_area_sq_mi}")
    times = [float(t) for t in rainfall_time_hrs]
    intensities = [float(v) for v in rainfall_intensity_in_per_hr]
    if not times or len(times) != len(intensities):
        raise ValueError("rainfall_time_hrs and rainfall_intensity_in_per_hr must be non-empty and equal length")
    for idx, (t, intensity) in enumerate(zip(times, intensities)):
        if not math.isfinite(t) or t < 0.0:
            raise ValueError(f"rainfall_time_hrs[{idx}] must be finite >= 0")
        if not math.isfinite(intensity) or intensity < 0.0:
            raise ValueError(f"rainfall_intensity_in_per_hr[{idx}] must be finite >= 0")
        if idx > 0 and t <= times[idx - 1]:
            raise ValueError("rainfall_time_hrs must be strictly increasing")

    retention_in = 1000.0 / curve_number - 10.0
    ia_in = 0.2 * retention_in

    def cumulative_q(precip_in: float) -> float:
        if precip_in <= ia_in:
            return 0.0
        excess = precip_in - ia_in
        return (excess * excess) / (excess + retention_in)

    cum_precip = 0.0
    prev_q = 0.0
    discharge_cfs: list[float] = [0.0]
    for idx in range(1, len(times)):
        dt_hr = times[idx] - times[idx - 1]
        cum_precip += intensities[idx - 1] * dt_hr
        q_now = cumulative_q(cum_precip)
        dq = q_now - prev_q
        q_cfs = (dq / dt_hr) * watershed_area_sq_mi * IN_PER_HR_PER_SQMI_TO_CFS
        discharge_cfs.append(round(q_cfs, 6))
        prev_q = q_now

    peak_cfs = max(discharge_cfs) if discharge_cfs else 0.0
    return {
        "time_hrs": times,
        "discharge_cfs": discharge_cfs,
        "total_runoff_inches": round(prev_q, 6),
        "peak_discharge_cfs": round(peak_cfs, 6),
        "model_version": SCS_MODEL_VERSION,
    }


def _max_stable_dt(
    elev: np.ndarray,
    depth: np.ndarray,
    dx_ft: float,
    manning_n: float,
) -> float:
    """Explicit diffusive CFL limit: dt <= dx^2 / (4 * D_max)."""
    eta = elev + depth
    d_max = 0.0

    # X-faces
    if elev.shape[1] > 1:
        h_flow_x = np.maximum(eta[:, :-1], eta[:, 1:]) - np.maximum(elev[:, :-1], elev[:, 1:])
        slope_x = np.abs(eta[:, :-1] - eta[:, 1:]) / dx_ft
        valid_x = (h_flow_x > 0.0) & (slope_x >= SLOPE_FLOOR)
        if np.any(valid_x):
            d_x = np.power(h_flow_x[valid_x], 5.0 / 3.0) / (manning_n * np.sqrt(slope_x[valid_x]))
            d_max = max(d_max, float(np.max(d_x)))

    # Y-faces
    if elev.shape[0] > 1:
        h_flow_y = np.maximum(eta[:-1, :], eta[1:, :]) - np.maximum(elev[:-1, :], elev[1:, :])
        slope_y = np.abs(eta[:-1, :] - eta[1:, :]) / dx_ft
        valid_y = (h_flow_y > 0.0) & (slope_y >= SLOPE_FLOOR)
        if np.any(valid_y):
            d_y = np.power(h_flow_y[valid_y], 5.0 / 3.0) / (manning_n * np.sqrt(slope_y[valid_y]))
            d_max = max(d_max, float(np.max(d_y)))

    if d_max <= 0.0:
        return float("inf")
    return (dx_ft * dx_ft) / (4.0 * d_max)


def run_diffusion_wave_2d(
    *,
    elevation_ft: Sequence[Sequence[float]],
    dx_ft: float,
    manning_n: float,
    duration_hrs: float,
    dt_sec: float,
    initial_depth_ft: Sequence[Sequence[float]] | None = None,
    rainfall_in_per_hr: float = 0.0,
    horizontal_crs: str = "EPSG:2966",
    vertical_datum: str = "NAVD88",
    geoid_model: str = "GEOID18",
) -> dict[str, Any]:
    """Execute deterministic 2D Manning diffusive-wave inundation model."""
    if horizontal_crs not in VALID_HORIZONTAL_CRS:
        raise ValueError(f"horizontal_crs must be one of {sorted(VALID_HORIZONTAL_CRS)}, got {horizontal_crs}")
    if vertical_datum != "NAVD88":
        raise ValueError(f"vertical_datum must be NAVD88, got {vertical_datum}")
    if not math.isfinite(dx_ft) or dx_ft <= 0.0:
        raise ValueError(f"dx_ft must be > 0, got {dx_ft}")
    if not math.isfinite(manning_n) or manning_n <= 0.0:
        raise ValueError(f"manning_n must be > 0, got {manning_n}")
    if not math.isfinite(duration_hrs) or duration_hrs <= 0.0:
        raise ValueError(f"duration_hrs must be > 0, got {duration_hrs}")
    if not math.isfinite(dt_sec) or dt_sec <= 0.0:
        raise ValueError(f"dt_sec must be > 0, got {dt_sec}")
    if not math.isfinite(rainfall_in_per_hr) or rainfall_in_per_hr < 0.0:
        raise ValueError(f"rainfall_in_per_hr must be >= 0, got {rainfall_in_per_hr}")

    elev = np.asarray(elevation_ft, dtype=float)
    if elev.ndim != 2 or elev.shape[0] == 0 or elev.shape[1] == 0:
        raise ValueError("elevation_ft must be a non-empty 2D grid")
    if not np.all(np.isfinite(elev)):
        raise ValueError("elevation_ft contains non-finite values")
    ny, nx = elev.shape

    if initial_depth_ft is not None:
        h = np.asarray(initial_depth_ft, dtype=float)
        if h.shape != (ny, nx):
            raise ValueError(f"initial_depth_ft shape {h.shape} does not match elevation_ft {(ny, nx)}")
        if not np.all(np.isfinite(h)):
            raise ValueError("initial_depth_ft contains non-finite values")
        h = np.maximum(0.0, h.copy())
    else:
        h = np.zeros((ny, nx), dtype=float)

    dt_max = _max_stable_dt(elev, h, dx_ft, manning_n)
    if dt_sec > dt_max:
        raise ValueError(
            f"dt_sec={dt_sec} violates explicit diffusive stability criterion "
            f"dt <= dx^2/(4*D_max) = {dt_max:.4e} s. Reduce dt_sec."
        )

    total_sec = duration_hrs * 3600.0
    n_steps = max(1, math.ceil(total_sec / dt_sec))
    dt = total_sec / n_steps
    rain_ft_per_sec = (rainfall_in_per_hr / 12.0) / 3600.0

    max_vel_fps = 0.0
    for _ in range(n_steps):
        eta = elev + h
        qx = np.zeros((ny, nx + 1), dtype=float)
        qy = np.zeros((ny + 1, nx), dtype=float)

        if nx > 1:
            h_fx = np.maximum(eta[:, :-1], eta[:, 1:]) - np.maximum(elev[:, :-1], elev[:, 1:])
            s_x = (eta[:, :-1] - eta[:, 1:]) / dx_ft
            abs_sx = np.abs(s_x)
            mask_x = (h_fx > 0.0) & (abs_sx >= SLOPE_FLOOR)
            mag_x = np.zeros_like(h_fx)
            mag_x[mask_x] = (1.0 / manning_n) * np.power(h_fx[mask_x], 5.0 / 3.0) * np.sqrt(abs_sx[mask_x])
            qx[:, 1:-1] = np.where(s_x > 0.0, mag_x, -mag_x)
            if np.any(mask_x):
                v_x = mag_x[mask_x] / np.maximum(h_fx[mask_x], 1e-6)
                max_vel_fps = max(max_vel_fps, float(np.max(v_x)))

        if ny > 1:
            h_fy = np.maximum(eta[:-1, :], eta[1:, :]) - np.maximum(elev[:-1, :], elev[1:, :])
            s_y = (eta[:-1, :] - eta[1:, :]) / dx_ft
            abs_sy = np.abs(s_y)
            mask_y = (h_fy > 0.0) & (abs_sy >= SLOPE_FLOOR)
            mag_y = np.zeros_like(h_fy)
            mag_y[mask_y] = (1.0 / manning_n) * np.power(h_fy[mask_y], 5.0 / 3.0) * np.sqrt(abs_sy[mask_y])
            qy[1:-1, :] = np.where(s_y > 0.0, mag_y, -mag_y)
            if np.any(mask_y):
                v_y = mag_y[mask_y] / np.maximum(h_fy[mask_y], 1e-6)
                max_vel_fps = max(max_vel_fps, float(np.max(v_y)))

        div_q = (qx[:, 1:] - qx[:, :-1] + qy[1:, :] - qy[:-1, :]) / dx_ft
        h = np.maximum(0.0, h + dt * (rain_ft_per_sec - div_q))
        if not np.all(np.isfinite(h)):
            raise RuntimeError("2D solver produced non-finite depths")

    max_depth_ft = float(np.max(h))
    flooded_cell_count = int(np.sum(h > 0.0))
    total_volume_ft3 = float(np.sum(h) * (dx_ft * dx_ft))
    wse_grid = elev + h

    # Approximate Froude number at max depth/velocity for regime diagnostic
    froude_max = max_vel_fps / math.sqrt(32.174 * max(max_depth_ft, 1e-3)) if max_depth_ft > 0.0 else 0.0

    input_hash = _canonical_sha256({
        "elevation_ft": [[round(float(v), 6) for v in row] for row in elev.tolist()],
        "dx_ft": dx_ft,
        "manning_n": manning_n,
        "duration_hrs": duration_hrs,
        "dt_sec": dt_sec,
        "rainfall_in_per_hr": rainfall_in_per_hr,
        "horizontal_crs": horizontal_crs,
        "vertical_datum": vertical_datum,
        "geoid_model": geoid_model,
    })

    return {
        "engine": "tsm-diffusion-2d",
        "model_version": MODEL_VERSION,
        "nx": nx,
        "ny": ny,
        "dx_ft": dx_ft,
        "n_steps": n_steps,
        "dt_used_sec": round(dt, 6),
        "cfl_dt_max_sec": None if math.isinf(dt_max) else round(dt_max, 6),
        "depth_ft": [[round(float(v), 6) for v in row] for row in h.tolist()],
        "wse_navd88_ft": [[round(float(v), 6) for v in row] for row in wse_grid.tolist()],
        "max_depth_ft": round(max_depth_ft, 6),
        "flooded_cell_count": flooded_cell_count,
        "total_volume_ft3": round(total_volume_ft3, 4),
        "max_velocity_fps": round(max_vel_fps, 4),
        "max_froude": round(froude_max, 4),
        "subcritical_assumption_ok": froude_max <= 1.0,
        "horizontal_crs": horizontal_crs,
        "vertical_datum": vertical_datum,
        "geoid_model": geoid_model,
        "input_sha256": input_hash,
        "authority_class": "MODEL_OUTPUT",
        "label": "MODELED + DERIVED",
        "human_review_required": True,
        "is_simulation_demo": False,
    }


def run_itzi_cli_solver(
    *,
    config_text: str,
    timeout_sec: int = 120,
) -> dict[str, Any]:
    """Invoke external Itzi 2D CLI if installed; fail closed if unavailable."""
    itzi_bin = shutil.which("itzi")
    if not itzi_bin:
        raise RuntimeError(
            "Itzi 2D CLI binary (`itzi`) is not installed in this environment. "
            "Use `tsm-diffusion-2d` or install Itzi + GRASS GIS."
        )
    with tempfile.TemporaryDirectory(prefix="tsm_itzi_") as tmp_dir:
        cfg_path = Path(tmp_dir) / "itzi_run.ini"
        cfg_path.write_text(config_text, encoding="utf-8")
        proc = subprocess.run(
            [itzi_bin, "run", str(cfg_path)],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Itzi CLI failed (exit {proc.returncode}): {proc.stderr.strip()}")
        return {
            "engine": "itzi-2d-cli",
            "returncode": proc.returncode,
            "stdout": proc.stdout[-4000:],
            "authority_class": "MODEL_OUTPUT",
            "label": "MODELED + DERIVED",
            "human_review_required": True,
        }
