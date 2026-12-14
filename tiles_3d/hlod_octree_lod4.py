from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Lod4GmlBuildingSpec:
    gml_id: str
    footprint_local_m: list[tuple[float, float]]
    base_elev_navd88_m: float
    eave_height_m: float
    ridge_height_m: float
    lod_level: int
    centroid_ecef_m: tuple[float, float, float]


def compute_morton_3d(nx: float, ny: float, nz: float) -> int:
    def clamp_10(v: float) -> int:
        return int(max(0.0, min(0.999999, v)) * 1024.0)

    def expand(v: int) -> int:
        v = (v | (v << 16)) & 0x030000FF
        v = (v | (v << 8)) & 0x0300F00F
        v = (v | (v << 4)) & 0x030C30C3
        v = (v | (v << 2)) & 0x09249249
        return v

    return expand(clamp_10(nx)) | (expand(clamp_10(ny)) << 1) | (expand(clamp_10(nz)) << 2)


def build_hlod_tileset_manifest(
    buildings: list[Lod4GmlBuildingSpec],
    output_tileset_path: Path,
    source_sha256: str,
) -> dict[str, Any]:
    if not buildings:
        raise ValueError("Cannot build HLOD tileset without at least one LOD4 building.")

    xs = [b.centroid_ecef_m[0] for b in buildings]
    ys = [b.centroid_ecef_m[1] for b in buildings]
    zs = [b.centroid_ecef_m[2] for b in buildings]
    cx = sum(xs) / len(xs)
    cy = sum(ys) / len(ys)
    cz = sum(zs) / len(zs)
    max_r = max(
        math.sqrt((b.centroid_ecef_m[0] - cx) ** 2 + (b.centroid_ecef_m[1] - cy) ** 2 + (b.centroid_ecef_m[2] - cz) ** 2)
        for b in buildings
    )
    root_radius = max(40.0, max_r + 25.0)

    children: list[dict[str, Any]] = []
    for b in buildings:
        bx, by, bz = b.centroid_ecef_m
        children.append(
            {
                "boundingVolume": {"sphere": [bx, by, bz, 22.0]},
                "geometricError": 0.5 if b.lod_level >= 4 else 2.5,
                "refine": "REPLACE",
                "content": {"uri": f"lod4/{b.gml_id}.glb"},
                "extras": {
                    "gmlId": b.gml_id,
                    "lodLevel": b.lod_level,
                    "baseElevNavd88M": b.base_elev_navd88_m,
                    "ridgeHeightM": b.ridge_height_m,
                },
            }
        )

    tileset = {
        "asset": {
            "version": "1.1",
            "tilesetVersion": "1.1.0-ce-c-hlod-lod4",
            "extras": {
                "horizontalCrs": "EPSG:2966",
                "verticalDatum": "NAVD88",
                "geoidModel": "GEOID18",
                "sourceSha256": source_sha256,
                "buildingCount": len(buildings),
            },
        },
        "geometricError": round(root_radius * 0.25, 3),
        "root": {
            "boundingVolume": {"sphere": [cx, cy, cz, root_radius]},
            "geometricError": round(root_radius * 0.12, 3),
            "refine": "ADD",
            "content": {"uri": "terrain_coarse.glb"},
            "children": children,
        },
    }
    output_tileset_path.parent.mkdir(parents=True, exist_ok=True)
    output_tileset_path.write_text(json.dumps(tileset, indent=2), encoding="utf-8")
    return tileset
