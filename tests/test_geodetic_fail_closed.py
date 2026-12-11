from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from geodetic_etl.datum_gate import GeodeticIntegrityError, validate_raster_datum
from hydraulics.freeboard_solver import (
    GageObservation,
    compute_depth_and_velocity_grids,
    compute_earthwork_cut_fill,
    evaluate_structure_freeboard,
)
from provenance_ledger.merkle_ledger import MerkleProvenanceLedger
from geodetic_etl.lod2_buildings import BuildingFootprintInput, extract_lod2_buildings
from hydraulics.temporal_engine import compare_temporal_frames, default_tristate_temporal_frames



def _write_test_geotiff(
    path: Path,
    epsg: int,
    values: np.ndarray,
    tags: dict[str, str] | None = None,
) -> None:
    transform = from_origin(2750000.0, 1000000.0, 2.0, 2.0)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=values.shape[0],
        width=values.shape[1],
        count=1,
        dtype="float32",
        crs=f"EPSG:{epsg}",
        transform=transform,
        nodata=-9999.0,
    ) as dst:
        dst.write(values.astype(np.float32), 1)
        if tags:
            dst.update_tags(**tags)


def test_fail_closed_rejects_geoid12b_and_quarantines(tmp_path: Path) -> None:
    bad_tif = tmp_path / "posey_geoid12b.tif"
    quarantine = tmp_path / "quarantine"
    _write_test_geotiff(
        bad_tif,
        epsg=2966,
        values=np.full((4, 4), 370.0),
        tags={"VERTICAL_DATUM": "NAVD88", "GEOID_MODEL": "GEOID12B"},
    )

    with pytest.raises(GeodeticIntegrityError, match="Geoid model mismatch"):
        validate_raster_datum(bad_tif, quarantine)

    quarantined_files = list(quarantine.glob("*.quarantine.json"))
    assert len(quarantined_files) == 1


def test_fail_closed_rejects_wgs84_ellipsoidal_mixing(tmp_path: Path) -> None:
    wgs84_tif = tmp_path / "unprojected_wgs84.tif"
    quarantine = tmp_path / "quarantine"
    _write_test_geotiff(wgs84_tif, epsg=4326, values=np.full((4, 4), 112.0))

    with pytest.raises(GeodeticIntegrityError, match="Horizontal EPSG mismatch"):
        validate_raster_datum(wgs84_tif, quarantine)


def test_gage_datum_cannot_compare_without_verified_navd88_zero() -> None:
    obs = GageObservation(
        station_id="USGS-03378500",
        raw_stage_ft=22.59,
        verified_gage_zero_navd88_ft=None,
        observed_at_utc="2026-12-11T16:00:00Z",
    )
    with pytest.raises(ValueError, match="lacks verified NAVD88 gage zero"):
        obs.to_wse_navd88_ft()


def test_freeboard_earthwork_and_merkle_provenance_chain(tmp_path: Path) -> None:
    quarantine = tmp_path / "quarantine"
    dtm_tif = tmp_path / "dtm.tif"
    prop_dtm_tif = tmp_path / "prop_dtm.tif"
    wse_tif = tmp_path / "wse_100yr.tif"

    valid_tags = {"VERTICAL_DATUM": "NAVD88", "GEOID_MODEL": "GEOID18"}
    _write_test_geotiff(dtm_tif, 2966, np.full((10, 10), 368.0), valid_tags)
    prop_grid = np.full((10, 10), 368.0)
    prop_grid[:5, :] = 367.0
    prop_grid[5:, :] = 369.0
    _write_test_geotiff(prop_dtm_tif, 2966, prop_grid, valid_tags)
    _write_test_geotiff(wse_tif, 2966, np.full((10, 10), 369.1), valid_tags)

    metrics = compute_depth_and_velocity_grids(
        dtm_tif, wse_tif, tmp_path / "depth.tif", tmp_path / "vel.tif", quarantine
    )
    assert abs(metrics["max_depth_ft"] - 1.1) < 0.01

    fb = evaluate_structure_freeboard(
        structure_id="POSEY-BLDG-00142",
        easting_ft=2750005.0,
        northing_ft=999995.0,
        lag_navd88_ft=370.5,
        lfe_navd88_ft=371.2,
        effective_bfe_navd88_ft=369.1,
        wse_raster_path=wse_tif,
        quarantine_dir=quarantine,
    )
    assert fb.lag_freeboard_ft == 1.4
    assert fb.risk_classification == "FREEBOARD_DEFICIENT"

    earthwork = compute_earthwork_cut_fill(dtm_tif, prop_dtm_tif, quarantine)
    assert earthwork["passes_312_iac_compensatory_storage"] is True

    ledger = MerkleProvenanceLedger(tmp_path / "ledger.jsonl")
    ledger.append_artifact(dtm_tif, epistemic_class="OBSERVED")
    ledger.append_artifact(
        wse_tif,
        epistemic_class="SCENARIO",
        pe_license_number="IN-PE-11900421",
        pe_full_name="Jane Doe, PE",
    )
    ok, msg = ledger.verify_integrity()
    assert ok, msg


def test_lod2_roof_extraction_and_igio_reconciliation(tmp_path: Path) -> None:
    quarantine = tmp_path / "quarantine"
    dtm_tif = tmp_path / "dtm.tif"
    dsm_tif = tmp_path / "dsm.tif"
    valid_tags = {"VERTICAL_DATUM": "NAVD88", "GEOID_MODEL": "GEOID18"}

    dtm_vals = np.full((12, 12), 370.0, dtype=np.float32)
    dsm_vals = np.full((12, 12), 370.0, dtype=np.float32)
    # Simulated gable roof (ridge ~ 24 ft above bare-earth DTM)
    dsm_vals[2:10, 2:10] = 384.0
    dsm_vals[4:8, 4:8] = 394.0

    _write_test_geotiff(dtm_tif, 2966, dtm_vals, valid_tags)
    _write_test_geotiff(dsm_tif, 2966, dsm_vals, valid_tags)

    features = extract_lod2_buildings(
        dtm_path=dtm_tif,
        dsm_path=dsm_tif,
        footprints=[
            BuildingFootprintInput(
                structure_id="POSEY-MV-00142",
                parcel_id="65-14-08-300-012.000-018",
                min_x_ft=2750004.0,
                min_y_ft=999980.0,
                max_x_ft=2750020.0,
                max_y_ft=999996.0,
                igio_height_ft=24.0,
            )
        ],
        quarantine_dir=quarantine,
    )
    assert len(features) == 1
    assert features[0].ground_lag_navd88_ft == 370.0
    assert features[0].ridge_height_ft >= 23.0
    assert features[0].reconciliation_status == "MATCHED"


def test_temporal_engine_fail_closed_gage_zero_gate() -> None:
    frames = {f.frame_id: f for f in default_tristate_temporal_frames()}
    assert frames["T_NOW_USGS"].datum_status == "BLOCKED_GAGE_DATUM_ONLY"
    assert frames["T_NOW_USGS"].wse_navd88_ft is None

    with pytest.raises(ValueError, match="lacks verified NAVD88 WSE"):
        compare_temporal_frames(
            frames["T0_2020_LIDAR"],
            frames["T_NOW_USGS"],
            structure_lag_navd88_ft=370.5,
            effective_bfe_navd88_ft=369.1,
        )

    cmp_res = compare_temporal_frames(
        frames["T0_2020_LIDAR"],
        frames["T_PLUS_100YR"],
        structure_lag_navd88_ft=370.5,
        effective_bfe_navd88_ft=369.1,
    )
    assert cmp_res.wse_delta_ft > 30.0
    assert cmp_res.inundation_change_ft > 0.0
