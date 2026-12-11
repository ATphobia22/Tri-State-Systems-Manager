from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import rasterio

from geodetic_etl.datum_gate import (
    AUTHORITATIVE_GEOID_MODEL,
    AUTHORITATIVE_HORIZONTAL_EPSG,
    AUTHORITATIVE_VERTICAL_DATUM,
    GeodeticReceipt,
    validate_raster_datum,
)


def build_pdal_dtm_dsm_pipeline(
    laz_path: Path,
    dtm_tif_path: Path,
    dsm_tif_path: Path,
    geoid_gtx_path: Path,
    source_horizontal_epsg: int,
    resolution_ft: float = 2.0,
) -> dict[str, Any]:
    if not geoid_gtx_path.exists():
        raise FileNotFoundError(
            f"NOAA GEOID18 grid required for NAVD88 transformation: {geoid_gtx_path}"
        )

    target_srs = f"EPSG:{AUTHORITATIVE_HORIZONTAL_EPSG}+5703"
    return {
        "pipeline": [
            {
                "type": "readers.las",
                "filename": str(laz_path),
                "override_srs": f"EPSG:{source_horizontal_epsg}",
            },
            {
                "type": "filters.reprojection",
                "in_srs": f"EPSG:{source_horizontal_epsg}",
                "out_srs": target_srs,
            },
            {
                "type": "filters.smrf",
                "ignore": "Classification[7:7]",
                "slope": 0.15,
                "window": 18.0,
                "threshold": 0.5,
                "scalar": 1.25,
            },
            {
                "type": "writers.gdal",
                "filename": str(dsm_tif_path),
                "gdaldriver": "GTiff",
                "output_type": "max",
                "resolution": resolution_ft,
                "nodata": -9999.0,
                "where": "Classification != 7",
                "gdalopts": [
                    "COMPRESS=DEFLATE",
                    "TILED=YES",
                    f"METADATA=VERTICAL_DATUM={AUTHORITATIVE_VERTICAL_DATUM}",
                ],
            },
            {
                "type": "filters.range",
                "limits": "Classification[2:2]",
            },
            {
                "type": "writers.gdal",
                "filename": str(dtm_tif_path),
                "gdaldriver": "GTiff",
                "output_type": "idw",
                "resolution": resolution_ft,
                "nodata": -9999.0,
                "gdalopts": [
                    "COMPRESS=DEFLATE",
                    "TILED=YES",
                    f"METADATA=VERTICAL_DATUM={AUTHORITATIVE_VERTICAL_DATUM}",
                ],
            },
        ]
    }


def stamp_authoritative_geotiff_tags(tif_path: Path) -> None:
    with rasterio.open(tif_path, "r+") as dst:
        dst.update_tags(
            VERTICAL_DATUM=AUTHORITATIVE_VERTICAL_DATUM,
            GEOID_MODEL=AUTHORITATIVE_GEOID_MODEL,
            HORIZONTAL_EPSG=str(AUTHORITATIVE_HORIZONTAL_EPSG),
            LINEAR_UNIT="US survey foot",
        )


def execute_lidar_ingestion(
    laz_path: Path,
    output_dir: Path,
    quarantine_dir: Path,
    geoid_gtx_path: Path,
    source_horizontal_epsg: int = 2966,
    resolution_ft: float = 2.0,
) -> tuple[GeodeticReceipt, GeodeticReceipt]:
    output_dir.mkdir(parents=True, exist_ok=True)
    dtm_path = output_dir / f"{laz_path.stem}_dtm_navd88.tif"
    dsm_path = output_dir / f"{laz_path.stem}_dsm_navd88.tif"

    pipeline_spec = build_pdal_dtm_dsm_pipeline(
        laz_path=laz_path,
        dtm_tif_path=dtm_path,
        dsm_tif_path=dsm_path,
        geoid_gtx_path=geoid_gtx_path,
        source_horizontal_epsg=source_horizontal_epsg,
        resolution_ft=resolution_ft,
    )

    tmp_json: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".pdal.json", delete=False, encoding="utf-8"
        ) as handle:
            json.dump(pipeline_spec, handle, indent=2)
            tmp_json = Path(handle.name)

        subprocess.run(
            ["pdal", "pipeline", str(tmp_json)],
            check=True,
            capture_output=True,
            text=True,
        )
    finally:
        if tmp_json is not None and tmp_json.exists():
            tmp_json.unlink()

    stamp_authoritative_geotiff_tags(dtm_path)
    stamp_authoritative_geotiff_tags(dsm_path)

    dtm_receipt = validate_raster_datum(dtm_path, quarantine_dir)
    dsm_receipt = validate_raster_datum(dsm_path, quarantine_dir)
    return dtm_receipt, dsm_receipt
