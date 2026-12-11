from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Literal

import numpy as np
import rasterio
from rasterio.windows import from_bounds

from geodetic_etl.datum_gate import (
    AUTHORITATIVE_GEOID_MODEL,
    AUTHORITATIVE_HORIZONTAL_EPSG,
    AUTHORITATIVE_VERTICAL_DATUM,
    validate_raster_datum,
)

RoofType = Literal["FLAT", "GABLE", "HIP", "COMPLEX"]
ReconciliationStatus = Literal["MATCHED", "DISCREPANCY_REVIEW", "MISSING_IGIO_HEIGHT"]


@dataclass(frozen=True)
class BuildingFootprintInput:
    structure_id: str
    parcel_id: str
    min_x_ft: float
    min_y_ft: float
    max_x_ft: float
    max_y_ft: float
    igio_height_ft: float | None = None


@dataclass(frozen=True)
class Lod2BuildingFeature:
    structure_id: str
    parcel_id: str
    horizontal_epsg: int
    vertical_datum: str
    geoid_model: str
    ground_lag_navd88_ft: float
    eave_height_ft: float
    ridge_height_ft: float
    roof_pitch_deg: float
    roof_type: RoofType
    igio_reported_height_ft: float | None
    height_delta_ft: float | None
    reconciliation_status: ReconciliationStatus
    epistemic_class: Literal["DERIVED"] = "DERIVED"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _classify_roof(ndsm_valid: np.ndarray, pitch_deg: float) -> RoofType:
    if ndsm_valid.size < 4 or pitch_deg < 4.0:
        return "FLAT"
    q25, q50, q90 = np.percentile(ndsm_valid, [25.0, 50.0, 90.0])
    spread = float(q90 - q25)
    if spread < 1.5:
        return "FLAT"
    skew_ratio = (q90 - q50) / spread if spread > 0 else 0.5
    if 0.35 <= skew_ratio <= 0.65:
        return "GABLE"
    if skew_ratio > 0.65:
        return "HIP"
    return "COMPLEX"


def extract_lod2_buildings(
    dtm_path: Path,
    dsm_path: Path,
    footprints: list[BuildingFootprintInput],
    quarantine_dir: Path,
    height_tolerance_ft: float = 3.0,
) -> list[Lod2BuildingFeature]:
    """Extract LOD2 roof parameters from paired EPSG:2966 NAVD88/GEOID18 DTM & DSM rasters."""
    validate_raster_datum(dtm_path, quarantine_dir)
    validate_raster_datum(dsm_path, quarantine_dir)

    results: list[Lod2BuildingFeature] = []

    with rasterio.open(dtm_path) as dtm_ds, rasterio.open(dsm_path) as dsm_ds:
        if dtm_ds.shape != dsm_ds.shape or dtm_ds.transform != dsm_ds.transform:
            raise ValueError(
                "FAIL-CLOSED: DTM and DSM rasters must share identical grid alignment and resolution."
            )

        dtm_nodata = dtm_ds.nodata if dtm_ds.nodata is not None else -9999.0
        dsm_nodata = dsm_ds.nodata if dsm_ds.nodata is not None else -9999.0
        dx_ft = abs(dtm_ds.transform.a)
        dy_ft = abs(dtm_ds.transform.e)

        for fp in footprints:
            if fp.min_x_ft >= fp.max_x_ft or fp.min_y_ft >= fp.max_y_ft:
                raise ValueError(f"FAIL-CLOSED: Invalid footprint bounds for {fp.structure_id}.")

            window = from_bounds(
                fp.min_x_ft, fp.min_y_ft, fp.max_x_ft, fp.max_y_ft, transform=dtm_ds.transform
            ).round_offsets().round_lengths()

            if window.width <= 0 or window.height <= 0:
                raise ValueError(
                    f"FAIL-CLOSED: Footprint {fp.structure_id} falls outside or below raster cell resolution."
                )

            dtm_arr = dtm_ds.read(1, window=window, boundless=True, fill_value=dtm_nodata).astype(np.float64)
            dsm_arr = dsm_ds.read(1, window=window, boundless=True, fill_value=dsm_nodata).astype(np.float64)

            valid_mask = (
                (dtm_arr != dtm_nodata)
                & (dsm_arr != dsm_nodata)
                & np.isfinite(dtm_arr)
                & np.isfinite(dsm_arr)
            )
            if not np.any(valid_mask):
                raise ValueError(
                    f"FAIL-CLOSED: No valid DTM/DSM cells inside footprint {fp.structure_id}."
                )

            ndsm = np.maximum(0.0, dsm_arr - dtm_arr)
            ndsm_valid = ndsm[valid_mask]
            dtm_valid = dtm_arr[valid_mask]

            lag_ft = float(np.min(dtm_valid))
            eave_ft = float(np.percentile(ndsm_valid, 25.0))
            ridge_ft = float(np.percentile(ndsm_valid, 95.0))

            if ndsm.shape[0] >= 2 and ndsm.shape[1] >= 2:
                grad_y, grad_x = np.gradient(np.where(valid_mask, ndsm, eave_ft), dy_ft, dx_ft)
                slope_mag = float(np.median(np.hypot(grad_x, grad_y)))
                pitch_deg = float(math.degrees(math.atan(slope_mag)))
            else:
                pitch_deg = 0.0

            roof_type = _classify_roof(ndsm_valid, pitch_deg)

            if fp.igio_height_ft is None:
                delta_ft = None
                reconciliation: ReconciliationStatus = "MISSING_IGIO_HEIGHT"
            else:
                delta_ft = round(ridge_ft - fp.igio_height_ft, 2)
                reconciliation = (
                    "MATCHED" if abs(delta_ft) <= height_tolerance_ft else "DISCREPANCY_REVIEW"
                )

            results.append(
                Lod2BuildingFeature(
                    structure_id=fp.structure_id,
                    parcel_id=fp.parcel_id,
                    horizontal_epsg=AUTHORITATIVE_HORIZONTAL_EPSG,
                    vertical_datum=AUTHORITATIVE_VERTICAL_DATUM,
                    geoid_model=AUTHORITATIVE_GEOID_MODEL,
                    ground_lag_navd88_ft=round(lag_ft, 3),
                    eave_height_ft=round(eave_ft, 2),
                    ridge_height_ft=round(ridge_ft, 2),
                    roof_pitch_deg=round(pitch_deg, 2),
                    roof_type=roof_type,
                    igio_reported_height_ft=round(fp.igio_height_ft, 2)
                    if fp.igio_height_ft is not None
                    else None,
                    height_delta_ft=delta_ft,
                    reconciliation_status=reconciliation,
                )
            )

    return results
