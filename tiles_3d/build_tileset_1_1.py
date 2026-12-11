from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer

from geodetic_etl.datum_gate import US_SURVEY_FOOT_TO_METER, validate_raster_datum


def export_dtm_to_glb(
    dtm_path: Path,
    glb_path: Path,
    quarantine_dir: Path,
    stride: int = 4,
) -> dict[str, list[float]]:
    receipt = validate_raster_datum(dtm_path, quarantine_dir)

    with rasterio.open(dtm_path) as ds:
        elev_ft = ds.read(1)[::stride, ::stride].astype(np.float64)
        rows, cols = elev_ft.shape
        nodata = ds.nodata if ds.nodata is not None else -9999.0
        elev_ft = np.where(elev_ft == nodata, np.nanmin(elev_ft[elev_ft != nodata]), elev_ft)

        row_idx, col_idx = np.meshgrid(
            np.arange(rows) * stride, np.arange(cols) * stride, indexing="ij"
        )
        xs_ft, ys_ft = rasterio.transform.xy(ds.transform, row_idx.ravel(), col_idx.ravel())
        xs_ft_arr = np.asarray(xs_ft, dtype=np.float64)
        ys_ft_arr = np.asarray(ys_ft, dtype=np.float64)
        zs_m_arr = elev_ft.ravel() * US_SURVEY_FOOT_TO_METER

    # Transform EPSG:2966 (ftUS) -> EPSG:4978 (WGS84 ECEF meters) for Cesium 3D Tiles 1.1
    transformer = Transformer.from_crs("EPSG:2966", "EPSG:4978", always_xy=True)
    x_ecef, y_ecef, z_ecef = transformer.transform(xs_ft_arr, ys_ft_arr, zs_m_arr)

    center = np.array([np.mean(x_ecef), np.mean(y_ecef), np.mean(z_ecef)], dtype=np.float64)
    local_verts = np.column_stack([x_ecef - center[0], y_ecef - center[1], z_ecef - center[2]]).astype(np.float32)

    indices: list[int] = []
    for r in range(rows - 1):
        for c in range(cols - 1):
            i0 = r * cols + c
            i1 = i0 + 1
            i2 = i0 + cols
            i3 = i2 + 1
            indices.extend([i0, i2, i1, i1, i2, i3])
    index_arr = np.asarray(indices, dtype=np.uint32)

    vert_bytes = local_verts.tobytes()
    idx_bytes = index_arr.tobytes()
    bin_blob = vert_bytes + idx_bytes
    while len(bin_blob) % 4 != 0:
        bin_blob += b"\x00"

    vmin = local_verts.min(axis=0).tolist()
    vmax = local_verts.max(axis=0).tolist()

    gltf = {
        "asset": {"version": "2.0", "generator": "TSM-CE-C-3DTiles-1.1"},
        "extensionsUsed": ["EXT_structural_metadata"],
        "extensions": {
            "EXT_structural_metadata": {
                "schema": {
                    "id": "tsm_terrain_schema",
                    "classes": {
                        "terrain_tile": {
                            "properties": {
                                "source_sha256": {"type": "STRING"},
                                "vertical_datum": {"type": "STRING"},
                                "geoid_model": {"type": "STRING"},
                            }
                        }
                    },
                }
            }
        },
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "translation": center.tolist()}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "mode": 4}]}],
        "buffers": [{"byteLength": len(bin_blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(vert_bytes), "target": 34962},
            {"buffer": 0, "byteOffset": len(vert_bytes), "byteLength": len(idx_bytes), "target": 34963},
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": len(local_verts),
                "type": "VEC3",
                "min": vmin,
                "max": vmax,
            },
            {
                "bufferView": 1,
                "componentType": 5125,
                "count": len(index_arr),
                "type": "SCALAR",
            },
        ],
    }

    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "

    total_length = 12 + 8 + len(json_bytes) + 8 + len(bin_blob)
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    with glb_path.open("wb") as out:
        out.write(struct.pack("<III", 0x46546C67, 2, total_length))
        out.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
        out.write(json_bytes)
        out.write(struct.pack("<II", len(bin_blob), 0x004E4942))
        out.write(bin_blob)

    tileset_path = glb_path.parent / "tileset.json"
    radius_m = float(np.linalg.norm(np.array(vmax) - np.array(vmin)) * 0.5)
    tileset = {
        "asset": {
            "version": "1.1",
            "tilesetVersion": "1.0.0-ce-c",
            "extras": {
                "horizontalCrs": "EPSG:2966",
                "verticalDatum": "NAVD88",
                "geoidModel": "GEOID18",
                "sourceSha256": receipt.sha256,
            },
        },
        "geometricError": max(1.0, radius_m * 0.05),
        "root": {
            "boundingVolume": {"sphere": [float(center[0]), float(center[1]), float(center[2]), radius_m]},
            "geometricError": 0.0,
            "refine": "REPLACE",
            "content": {"uri": glb_path.name},
        },
    }
    tileset_path.write_text(json.dumps(tileset, indent=2), encoding="utf-8")
    return {"center_ecef_m": center.tolist(), "min_local_m": vmin, "max_local_m": vmax}
