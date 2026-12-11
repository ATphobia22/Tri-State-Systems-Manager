from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import rasterio
from rasterio.transform import rowcol

from geodetic_etl.datum_gate import validate_raster_datum


@dataclass(frozen=True)
class GageObservation:
    station_id: str
    raw_stage_ft: float
    verified_gage_zero_navd88_ft: float | None
    observed_at_utc: str
    is_provisional: bool = True

    def to_wse_navd88_ft(self) -> float:
        if self.verified_gage_zero_navd88_ft is None:
            raise ValueError(
                f"FAIL-CLOSED: Station {self.station_id} lacks verified NAVD88 gage zero; "
                "cannot compare raw GAGE_DATUM stage against NAVD88 BFE/LAG."
            )
        return round(self.raw_stage_ft + self.verified_gage_zero_navd88_ft, 4)


@dataclass(frozen=True)
class StructureFreeboardResult:
    structure_id: str
    easting_ft: float
    northing_ft: float
    lag_navd88_ft: float
    lfe_navd88_ft: float | None
    effective_bfe_navd88_ft: float
    modeled_wse_navd88_ft: float
    lag_freeboard_ft: float
    lfe_freeboard_ft: float | None
    inundation_depth_ft: float
    risk_classification: Literal["ABOVE_BFE_SAFE", "FREEBOARD_DEFICIENT", "INUNDATED"]
    epistemic_status: Literal["DERIVED", "SCENARIO"]


def compute_depth_and_velocity_grids(
    dtm_path: Path,
    wse_path: Path,
    output_depth_path: Path,
    output_velocity_path: Path,
    quarantine_dir: Path,
    mannings_n: float = 0.035,
) -> dict[str, float]:
    validate_raster_datum(dtm_path, quarantine_dir)
    validate_raster_datum(wse_path, quarantine_dir)

    with rasterio.open(dtm_path) as dtm_ds, rasterio.open(wse_path) as wse_ds:
        if dtm_ds.shape != wse_ds.shape or dtm_ds.transform != wse_ds.transform:
            raise ValueError("FAIL-CLOSED: DTM and WSE grids must share identical grid alignment and cell size.")

        dtm = dtm_ds.read(1).astype(np.float64)
        wse = wse_ds.read(1).astype(np.float64)
        nodata = dtm_ds.nodata if dtm_ds.nodata is not None else -9999.0
        dx_ft = abs(dtm_ds.transform.a)
        dy_ft = abs(dtm_ds.transform.e)

        valid_mask = (dtm != nodata) & (wse != nodata) & np.isfinite(dtm) & np.isfinite(wse)
        depth = np.where(valid_mask, np.maximum(0.0, wse - dtm), nodata)

        grad_y, grad_x = np.gradient(np.where(valid_mask, wse, 0.0), dy_ft, dx_ft)
        slope = np.hypot(grad_x, grad_y)
        wet_depth = np.where(valid_mask & (depth > 0.01), depth, 0.0)
        velocity = np.where(
            valid_mask,
            (1.486 / mannings_n) * np.power(wet_depth, 2.0 / 3.0) * np.sqrt(slope),
            nodata,
        )

        profile = dtm_ds.profile.copy()
        profile.update(dtype="float32", count=1, nodata=float(nodata), compress="deflate")

        output_depth_path.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(output_depth_path, "w", **profile) as dst_depth:
            dst_depth.write(depth.astype(np.float32), 1)
            dst_depth.update_tags(VERTICAL_DATUM="NAVD88", GEOID_MODEL="GEOID18")

        with rasterio.open(output_velocity_path, "w", **profile) as dst_vel:
            dst_vel.write(velocity.astype(np.float32), 1)
            dst_vel.update_tags(VERTICAL_DATUM="NAVD88", GEOID_MODEL="GEOID18")

    wet_cells = depth[(valid_mask) & (depth > 0.0)]
    cell_area_sqft = dx_ft * dy_ft
    flood_volume_acre_ft = float(np.sum(wet_cells) * cell_area_sqft / 43560.0) if wet_cells.size else 0.0
    max_depth_ft = float(np.max(wet_cells)) if wet_cells.size else 0.0
    return {
        "max_depth_ft": round(max_depth_ft, 4),
        "inundated_area_acres": round(float(wet_cells.size * cell_area_sqft / 43560.0), 4),
        "flood_volume_acre_ft": round(flood_volume_acre_ft, 4),
    }


def evaluate_structure_freeboard(
    structure_id: str,
    easting_ft: float,
    northing_ft: float,
    lag_navd88_ft: float,
    lfe_navd88_ft: float | None,
    effective_bfe_navd88_ft: float,
    wse_raster_path: Path,
    quarantine_dir: Path,
) -> StructureFreeboardResult:
    validate_raster_datum(wse_raster_path, quarantine_dir)

    with rasterio.open(wse_raster_path) as wse_ds:
        r, c = rowcol(wse_ds.transform, easting_ft, northing_ft)
        if not (0 <= r < wse_ds.height and 0 <= c < wse_ds.width):
            raise IndexError(f"Structure {structure_id} coordinates ({easting_ft}, {northing_ft}) outside WSE raster.")
        modeled_wse = float(wse_ds.read(1)[r, c])

    lag_freeboard = round(lag_navd88_ft - effective_bfe_navd88_ft, 3)
    lfe_freeboard = round(lfe_navd88_ft - effective_bfe_navd88_ft, 3) if lfe_navd88_ft is not None else None
    inundation_depth = round(max(0.0, modeled_wse - lag_navd88_ft), 3)

    if inundation_depth > 0.0:
        risk: Literal["ABOVE_BFE_SAFE", "FREEBOARD_DEFICIENT", "INUNDATED"] = "INUNDATED"
    elif lag_freeboard < 2.0:
        risk = "FREEBOARD_DEFICIENT"
    else:
        risk = "ABOVE_BFE_SAFE"

    return StructureFreeboardResult(
        structure_id=structure_id,
        easting_ft=easting_ft,
        northing_ft=northing_ft,
        lag_navd88_ft=round(lag_navd88_ft, 3),
        lfe_navd88_ft=round(lfe_navd88_ft, 3) if lfe_navd88_ft is not None else None,
        effective_bfe_navd88_ft=round(effective_bfe_navd88_ft, 3),
        modeled_wse_navd88_ft=round(modeled_wse, 3),
        lag_freeboard_ft=lag_freeboard,
        lfe_freeboard_ft=lfe_freeboard,
        inundation_depth_ft=inundation_depth,
        risk_classification=risk,
        epistemic_status="SCENARIO",
    )


def compute_earthwork_cut_fill(
    baseline_dtm_path: Path,
    proposed_dtm_path: Path,
    quarantine_dir: Path,
    compensatory_ratio_required: float = 1.0,
) -> dict[str, float | bool]:
    validate_raster_datum(baseline_dtm_path, quarantine_dir)
    validate_raster_datum(proposed_dtm_path, quarantine_dir)

    with rasterio.open(baseline_dtm_path) as base_ds, rasterio.open(proposed_dtm_path) as prop_ds:
        if base_ds.shape != prop_ds.shape or base_ds.transform != prop_ds.transform:
            raise ValueError("FAIL-CLOSED: Baseline and proposed DTMs must share identical grid alignment.")
        base = base_ds.read(1).astype(np.float64)
        prop = prop_ds.read(1).astype(np.float64)
        nodata = base_ds.nodata if base_ds.nodata is not None else -9999.0
        cell_area_sqft = abs(base_ds.transform.a * base_ds.transform.e)

    valid = (base != nodata) & (prop != nodata) & np.isfinite(base) & np.isfinite(prop)
    delta = np.where(valid, prop - base, 0.0)

    fill_cu_yd = float(np.sum(delta[delta > 0.0]) * cell_area_sqft / 27.0)
    cut_cu_yd = float(np.sum(np.abs(delta[delta < 0.0])) * cell_area_sqft / 27.0)
    net_cu_yd = fill_cu_yd - cut_cu_yd
    passes_compensatory = cut_cu_yd >= (fill_cu_yd * compensatory_ratio_required)

    return {
        "cut_volume_cu_yd": round(cut_cu_yd, 2),
        "fill_volume_cu_yd": round(fill_cu_yd, 2),
        "net_earthwork_cu_yd": round(net_cu_yd, 2),
        "compensatory_ratio_achieved": round(cut_cu_yd / fill_cu_yd, 3) if fill_cu_yd > 0 else 999.0,
        "passes_312_iac_compensatory_storage": passes_compensatory,
    }
