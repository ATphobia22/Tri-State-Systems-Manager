"""OGC CityGML 3.0 / CityJSON 2.0 LOD0-LOD4 converter & validator.

Standards references:
- OGC CityGML 3.0 Conceptual Model: https://www.ogc.org/standards/citygml/
- CityJSON 2.0.2 Specification:       https://www.cityjson.org/specs/
- OGC 3D Tiles 1.1 (22-025r4):        https://docs.ogc.org/cs/22-025r4/22-025r4.html

Converts 2D building footprints + optional measured/derived heights into valid
minimal CityJSON 2.0 objects with quantized integer vertices, explicit transform,
SHA-256 provenance, and honest height classification (never inventing surveyed heights).
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any

FTUS_TO_METERS = 1200.0 / 3937.0

LOD_SPECIFICATION_MATRIX: list[dict[str, Any]] = [
    {
        "lod": "0",
        "citygml_3_0_tier": "LOD0 Footprint / RoofEdge",
        "geometry_type": "MultiSurface (2D/2.5D)",
        "primary_source": "Indiana GIO / Posey County building footprints",
        "tsm_status": "AVAILABLE",
    },
    {
        "lod": "1",
        "citygml_3_0_tier": "LOD1 Extruded Prism",
        "geometry_type": "Solid (flat-top extrusion)",
        "primary_source": "Footprint + LiDAR/COPC height (22,815 of 23,082 Posey)",
        "tsm_status": "PARTIAL (267 mesh ID gaps; 2,565 unavailable LiDAR)",
    },
    {
        "lod": "2",
        "citygml_3_0_tier": "LOD2 Generalized Roof & Walls",
        "geometry_type": "Solid + RoofSurface / WallSurface / GroundSurface",
        "primary_source": "USGS 3DEP QL1/QL2 Class 6 LiDAR roof planes",
        "tsm_status": "CONVERTER_READY / PARTIAL_GEOMETRY",
    },
    {
        "lod": "3",
        "citygml_3_0_tier": "LOD3 Architectural Openings",
        "geometry_type": "Solid + Door / Window / Facade semantics",
        "primary_source": "Street-level / photogrammetric reconstruction",
        "tsm_status": "SCHEMA_READY / NOT_SURVEYED_COUNTYWIDE",
    },
    {
        "lod": "4",
        "citygml_3_0_tier": "LOD4 Interior Spaces (CityGML 2.0 compat / 3.0 Storey)",
        "geometry_type": "Storey / Room / InteriorSurface",
        "primary_source": "Authorized BIM / IFC / field survey only",
        "tsm_status": "SCHEMA_READY / REQUIRES_AUTHORIZED_BIM",
    },
]


def _polygon_area_xy(ring: list[list[float]]) -> float:
    """Signed shoelace area in planar XY units."""
    if len(ring) < 3:
        return 0.0
    acc = 0.0
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        acc += x1 * y2 - x2 * y1
    return abs(acc) * 0.5


def convert_building_to_cityjson(
    building_id: str,
    footprint_xy: list[list[float]],
    base_elevation_ft: float,
    roof_height_ft: float | None,
    target_lod: str = "1",
    crs_epsg: int = 2966,
    height_provenance: str = "DERIVED_SCREENING",
    roof_type: str = "flat",
) -> dict[str, Any]:
    """Convert a single footprint ring into a valid CityJSON 2.0 document."""
    if not building_id.strip():
        raise ValueError("building_id must be non-empty")
    if target_lod not in {"0", "1", "2", "3", "4"}:
        raise ValueError(f"Unsupported target_lod {target_lod!r}; expected '0'..'4'")
    if len(footprint_xy) < 3:
        raise ValueError("footprint_xy must contain at least 3 vertices")
    if not math.isfinite(base_elevation_ft):
        raise ValueError("base_elevation_ft must be finite")

    # Ensure clean non-duplicated open ring for indexing
    ring = [[float(p[0]), float(p[1])] for p in footprint_xy]
    if ring[0] == ring[-1]:
        ring = ring[:-1]
    if len(ring) < 3:
        raise ValueError("footprint_xy must contain at least 3 distinct vertices")

    area_sq_ft = _polygon_area_xy(ring)
    if area_sq_ft <= 0.0:
        raise ValueError("footprint_xy must have positive area")

    # Fail closed on missing height for volumetric LOD >= 1
    if target_lod in {"1", "2", "3", "4"} and (roof_height_ft is None or not math.isfinite(roof_height_ft) or roof_height_ft <= 0.0):
        raise ValueError(f"LOD{target_lod} requires a positive finite roof_height_ft; do not invent heights")

    scale = [0.001, 0.001, 0.001]
    min_x = min(p[0] for p in ring)
    min_y = min(p[1] for p in ring)
    translate = [round(min_x, 3), round(min_y, 3), round(base_elevation_ft, 3)]

    def q(x: float, y: float, z: float) -> list[int]:
        return [
            int(round((x - translate[0]) / scale[0])),
            int(round((y - translate[1]) / scale[1])),
            int(round((z - translate[2]) / scale[2])),
        ]

    vertices: list[list[int]] = []
    n = len(ring)
    for x, y in ring:
        vertices.append(q(x, y, base_elevation_ft))

    geometry_entry: dict[str, Any]
    volume_cu_ft: float | None = None

    if target_lod == "0":
        geometry_entry = {
            "type": "MultiSurface",
            "lod": "0",
            "boundaries": [[list(range(n))]],
        }
    else:
        assert roof_height_ft is not None
        top_z = base_elevation_ft + roof_height_ft
        for x, y in ring:
            vertices.append(q(x, y, top_z))

        # Ground, Roof, and Wall surfaces
        ground_face = [list(reversed(range(n)))]
        wall_faces = []
        for i in range(n):
            j = (i + 1) % n
            wall_faces.append([[i, j, n + j, n + i]])

        if target_lod == "2" and roof_type in {"gable", "hip", "pitched"}:
            cx = sum(p[0] for p in ring) / n
            cy = sum(p[1] for p in ring) / n
            ridge_z = top_z + (roof_height_ft * 0.25)
            apex_idx = len(vertices)
            vertices.append(q(cx, cy, ridge_z))
            roof_faces = [[[n + i, n + ((i + 1) % n), apex_idx]] for i in range(n)]
            volume_cu_ft = area_sq_ft * (roof_height_ft + (roof_height_ft * 0.25) / 3.0)
        else:
            roof_faces = [[list(range(n, 2 * n))]]
            volume_cu_ft = area_sq_ft * roof_height_ft

        boundaries = [ground_face + wall_faces + roof_faces]
        geometry_entry = {
            "type": "Solid",
            "lod": target_lod,
            "boundaries": boundaries,
        }
        if target_lod in {"2", "3", "4"}:
            surface_types = (
                [{"type": "GroundSurface"}]
                + [{"type": "WallSurface"} for _ in wall_faces]
                + [{"type": "RoofSurface"} for _ in roof_faces]
            )
            geometry_entry["semantics"] = {
                "surfaces": surface_types,
                "values": [list(range(len(surface_types)))],
            }

    doc: dict[str, Any] = {
        "type": "CityJSON",
        "version": "2.0",
        "transform": {"scale": scale, "translate": translate},
        "metadata": {
            "referenceSystem": f"https://www.opengis.net/def/crs/EPSG/0/{crs_epsg}",
            "verticalDatum": "NAVD88",
            "geoidModel": "GEOID18",
            "heightProvenance": height_provenance,
            "epistemicClass": "DERIVED",
            "certificationState": "SCREENING_UNVERIFIED",
        },
        "CityObjects": {
            building_id: {
                "type": "Building",
                "attributes": {
                    "footprintAreaSqFt": round(area_sq_ft, 2),
                    "roofHeightFt": round(roof_height_ft, 3) if roof_height_ft is not None else None,
                    "estimatedVolumeCuFt": round(volume_cu_ft, 2) if volume_cu_ft is not None else None,
                    "estimatedVolumeM3": round(volume_cu_ft * (FTUS_TO_METERS ** 3), 2) if volume_cu_ft is not None else None,
                    "roofType": roof_type,
                    "targetLod": target_lod,
                    "requiresSurveyVerification": target_lod in {"3", "4"},
                },
                "geometry": [geometry_entry],
            }
        },
        "vertices": vertices,
    }
    doc["metadata"]["payloadSha256"] = hashlib.sha256(
        json.dumps(doc, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return doc
