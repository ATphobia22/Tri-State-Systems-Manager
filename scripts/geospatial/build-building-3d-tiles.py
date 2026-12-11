#!/usr/bin/env python3
"""Generate deterministic OGC 3D Tiles 1.1 LOD1 building blocks.

Input: authoritative IGIO building-footprint GeoJSON with ground elevations
in ft NAVD88 and optional flood-depth screening values.

For each building feature a simple LOD1 block model (extruded prism) is
generated as a GLB in a tile-local ENU frame, following the same pattern as
scripts/geospatial/build-terrain-3d-tiles.py:
  - horizontal placement uses WGS84 ellipsoidal surface geometry
  - an explicitly documented, source-declared per-feature GEOID18 undulation
    can adjust NAVD88 elevation into a nominal ellipsoidal visual offset
  - missing geoid values retain a clearly labeled, unverified legacy preview
    and --require-geoid-placement blocks such legacy placement

This is visualization data, not survey-grade engineering geometry.
Building heights use observed or derived LiDAR evidence when available; --extrusion-ft estimates are screening-only. Footprints are LiDAR-derived
IGIO building polygons rather than survey-grade building geometry, and flood
coloring reflects screening-grade depth values, not certified flood determinations.

Determinism: features are processed in ascending IGIO object ID order, the
extrusion height and colors are fixed constants, polygon triangulation is a
deterministic ear-clipping implementation, and JSON is emitted with stable
ordering. Same input bytes => same output bytes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from shapely.geometry import Polygon, MultiPolygon, shape
from shapely.geometry.polygon import orient
from shapely.ops import triangulate

WGS84_A = 6378137.0
WGS84_E2 = 6.6943799901413165e-3
FT_TO_M = 0.3048  # historical preview-only interpretation
FTUS_TO_M = 1200.0 / 3937.0  # exact US-survey-foot conversion

# Fixed LOD1 visualization constants (documented estimates, not surveyed).
DEFAULT_EXTRUSION_FT = 10.0
COLOR_FLOODED = [0.20, 0.45, 0.85, 1.0]   # blue tint: screening depth > 0
COLOR_DRY = [0.60, 0.57, 0.52, 1.0]       # neutral warm gray

GENERATOR = "TSM deterministic building 3D Tiles converter v1"


def surface(lon_deg: float, lat_deg: float) -> tuple[float, float, float]:
    lon, lat = math.radians(lon_deg), math.radians(lat_deg)
    s, c = math.sin(lat), math.cos(lat)
    n = WGS84_A / math.sqrt(1.0 - WGS84_E2 * s * s)
    return n * c * math.cos(lon), n * c * math.sin(lon), n * (1.0 - WGS84_E2) * s


def enu_basis(lon_deg: float, lat_deg: float) -> tuple[tuple[float, float, float], ...]:
    lon, lat = math.radians(lon_deg), math.radians(lat_deg)
    return (
        (-math.sin(lon), math.cos(lon), 0.0),
        (-math.sin(lat) * math.cos(lon), -math.sin(lat) * math.sin(lon), math.cos(lat)),
        (math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)),
    )


def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def norm(v):
    d = math.sqrt(dot(v, v))
    return (0.0, 0.0, 1.0) if d == 0.0 else (v[0] / d, v[1] / d, v[2] / d)


def signed_area_2d(pts) -> float:
    s = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        s += x0 * y1 - x1 * y0
    return s / 2.0


def ear_clip(pts) -> list[tuple[int, int, int]]:
    """Deterministic ear-clipping triangulation of a simple polygon.

    pts: list of (x, y) with no duplicated closing vertex. Returns triangle
    index triples with consistent orientation matching the input winding.
    """
    n = len(pts)
    if n < 3:
        return []
    if n == 3:
        return [(0, 1, 2)]
    ccw = signed_area_2d(pts) > 0.0

    def is_convex(prev, cur, nxt) -> bool:
        ux, uy = pts[cur][0] - pts[prev][0], pts[cur][1] - pts[prev][1]
        vx, vy = pts[nxt][0] - pts[cur][0], pts[nxt][1] - pts[cur][1]
        z = ux * vy - uy * vx
        return z > 0.0 if ccw else z < 0.0

    def in_triangle(px, py, ax, ay, bx, by, cx, cy) -> bool:
        # Barycentric sign test with a small tolerance; points on the edge
        # count as inside so ears are only cut when strictly clear.
        def sign(x0, y0, x1, y1, x2, y2):
            return (x0 - x2) * (y1 - y2) - (x1 - x2) * (y0 - y2)
        d1 = sign(px, py, ax, ay, bx, by)
        d2 = sign(px, py, bx, by, cx, cy)
        d3 = sign(px, py, cx, cy, ax, ay)
        has_neg = (d1 < -1e-12) or (d2 < -1e-12) or (d3 < -1e-12)
        has_pos = (d1 > 1e-12) or (d2 > 1e-12) or (d3 > 1e-12)
        return not (has_neg and has_pos)

    remaining = list(range(n))
    tris: list[tuple[int, int, int]] = []
    guard = 0
    while len(remaining) > 3 and guard < n * n:
        guard += 1
        cut = False
        m = len(remaining)
        for i in range(m):
            prev, cur, nxt = remaining[(i - 1) % m], remaining[i], remaining[(i + 1) % m]
            if not is_convex(prev, cur, nxt):
                continue
            ax, ay = pts[prev]
            bx, by = pts[cur]
            cx, cy = pts[nxt]
            ear_clear = True
            for j in remaining:
                if j in (prev, cur, nxt):
                    continue
                if in_triangle(pts[j][0], pts[j][1], ax, ay, bx, by, cx, cy):
                    ear_clear = False
                    break
            if ear_clear:
                tris.append((prev, cur, nxt))
                del remaining[i]
                cut = True
                break
        if not cut:
            break  # degenerate; fall back below
    if len(remaining) == 3:
        tris.append((remaining[0], remaining[1], remaining[2]))
    elif len(remaining) > 3:
        # Degenerate fallback: fan from vertex 0 (deterministic).
        for i in range(1, len(remaining) - 1):
            tris.append((remaining[0], remaining[i], remaining[i + 1]))
    return tris


def geometry_for_feature(geometry) -> list[Polygon]:
    """Preserve every valid polygon, component and courtyard hole.

    Never repair source geometry silently: any invalid ring must be reconciled
    against the authoritative OBJECTID before being modeled.
    """
    if not isinstance(geometry, dict):
        return []
    try:
        polygon = shape(geometry)
    except (ValueError, TypeError, KeyError):
        return []
    if polygon.is_empty or not polygon.is_valid:
        return []
    if isinstance(polygon, Polygon):
        components = [polygon]
    elif isinstance(polygon, MultiPolygon):
        components = list(polygon.geoms)
    else:
        return []
    return [orient(p, sign=1.0) for p in components if p.area > 0 and p.is_valid]


def local_polygon(poly: Polygon, origin, axes) -> Polygon:
    """Project footprint rings into an ECEF-origin local ENU meter frame."""
    def project(ring):
        coords = []
        for lon, lat, *_ in ring.coords:
            if not (math.isfinite(lon) and math.isfinite(lat)
                    and -180 <= lon <= 180 and -90 <= lat <= 90):
                raise ValueError("invalid geographic footprint coordinate")
            d = sub(surface(lon, lat), origin)
            coords.append((dot(d, axes[0]), dot(d, axes[1])))
        return coords
    result = Polygon(project(poly.exterior), [project(hole) for hole in poly.interiors])
    if not result.is_valid or result.area <= 0:
        raise ValueError("source polygon collapsed/invalid after ENU projection")
    return orient(result, sign=1.0)


def triangulate_polygon(poly: Polygon, origin, axes) -> list[tuple]:
    """Triangulate polygons with holes, proving coverage before mesh emission.

    Delaunay triangles are intersected against the actual polygon. This is
    necessary for concave outlines and inner courtyards; triangulating only the
    largest exterior ring would invent roof surface over holes.
    """
    footprint = local_polygon(poly, origin, axes)
    tris = []
    for candidate in triangulate(footprint):
        clipped = candidate.intersection(footprint)
        if clipped.is_empty:
            continue
        parts = [clipped] if isinstance(clipped, Polygon) else (
            list(clipped.geoms) if isinstance(clipped, MultiPolygon) else
            [g for g in getattr(clipped, "geoms", []) if isinstance(g, Polygon)]
        )
        for part in parts:
            if part.is_empty or part.area <= 1e-14:
                continue
            for triangle in triangulate(part):
                if part.covers(triangle) and triangle.area > 1e-14:
                    coords = list(triangle.exterior.coords)[:3]
                    tris.append(tuple((float(x), float(y)) for x, y in coords))
    covered = sum(abs(signed_area_2d(t)) for t in tris)
    if abs(covered - footprint.area) > max(1e-8, footprint.area * 1e-7):
        raise ValueError(
            f"Topology-safe triangulation incomplete: expected area {footprint.area:.7f}, "
            f"generated {covered:.7f}"
        )
    return tris


def ground_elevation_ft(props) -> float | None:
    # The source-verified 2020 COPC ground median takes precedence over a
    # project-sidecar DEM join. A numeric DEM sample is not an authority proof.
    if (props.get("lidarHeightStatus") == "OK"
            and props.get("heightProvenance") == "DERIVED"
            and props.get("lidarHeightDatum") == "NAVD88"
            and props.get("lidarHeightUnit") == "ftUS"
            and props.get("lidarHeightDatumVerified") is True):
        value = props.get("lidarGroundElevM")
        if type(value) in (int, float) and math.isfinite(value):
            return float(value) / (1200.0 / 3937.0)

    # A future DEM source may be used only after its own source-level vertical
    # reference evidence is independently verified and expressed in ftUS.
    verified_dem = (
        props.get("elevationDatumEvidenceClass") == "INDEPENDENTLY_VERIFIED_SOURCE"
        and props.get("elevationVerticalDatum") == "NAVD88"
        and props.get("elevationVerticalUnits") in ("ftUS", "US survey foot")
        and props.get("groundElevationUnit") == "ftUS"
    )
    if verified_dem:
        for key in ("groundElevationMeanFt", "groundElevationFt",
                    "groundElevationMinFt", "groundElevationMaxFt"):
            value = props.get(key)
            if type(value) in (int, float) and math.isfinite(value):
                return float(value)
    return None


def ground_elevation_provenance(props) -> str:
    if (props.get("lidarHeightStatus") == "OK"
            and props.get("heightProvenance") == "DERIVED"
            and props.get("lidarHeightDatum") == "NAVD88"
            and props.get("lidarHeightUnit") == "ftUS"
            and props.get("lidarHeightDatumVerified") is True):
        return "LIDAR_GROUND_MEDIAN_NAVD88"
    if (props.get("elevationDatumEvidenceClass") == "INDEPENDENTLY_VERIFIED_SOURCE"
            and props.get("elevationVerticalDatum") == "NAVD88"
            and props.get("elevationVerticalUnits") in ("ftUS", "US survey foot")
            and props.get("groundElevationUnit") == "ftUS"):
        return "FOOTPRINT_DEM_INDEPENDENTLY_VERIFIED"
    return "UNVERIFIED_ELEVATION_SOURCE_REJECTED"


def geoid_placement(props: dict) -> tuple[float, str]:
    """Return a declared signed geoid separation in metres for visual placement.

    A declared N is never equivalent to independently validated NGS grid
    interpolation or a NAD83(2011) -> WGS84 reference-frame transformation.
    The legacy zero-offset preview is explicitly classified as unverified.
    """
    keys = ("geoidUndulationM", "geoidModel", "geoidHorizontalFrame",
            "geoidSourceUrl")
    if not any(key in props for key in keys):
        return 0.0, "NAVD88_AS_ELLIPSOID_UNVERIFIED_PREVIEW"
    n = props.get("geoidUndulationM")
    if type(n) not in (int, float) or not math.isfinite(n) or not -120.0 <= n <= 120.0:
        raise ValueError("GEOID undulation must be a finite source-declared metre value")
    if props.get("groundElevationDatum") != "NAVD88":
        raise ValueError("NAVD88 groundElevationDatum required for GEOID placement")
    if (props.get("groundElevationUnit") != "ftUS" or
            props.get("lidarHeightUnit") != "ftUS"):
        raise ValueError("GEOID-adjusted ground and roof elevations require explicit ftUS units")
    if (props.get("geoidModel") != "GEOID18" or
            props.get("geoidHorizontalFrame") != "NAD83(2011)"):
        raise ValueError("GEOID18 NAD83(2011) model and horizontal frame required")
    uri = props.get("geoidSourceUrl")
    if (not isinstance(uri, str) or
            not uri.startswith(("https://geodesy.noaa.gov/", "https://www.geodesy.noaa.gov/"))):
        raise ValueError("GEOID source must identify an NGS HTTPS publication")
    return float(n), "SOURCE_DECLARED_GEOID18_VISUAL_ONLY"


def is_flooded(props) -> bool:
    if props.get("isFlooded") is True:
        return True
    d = props.get("floodDepthFt")
    return isinstance(d, (int, float)) and d > 0.0


@dataclass
class BuildingTile:
    source_id: int
    uri: str
    center: tuple[float, float, float]   # ENU local frame
    half: tuple[float, float, float]
    origin: tuple[float, float, float]   # ECEF
    axes: tuple[tuple[float, float, float], ...]
    flooded: bool
    ground_ft: float
    height_ft: float
    height_provenance: str
    component_count: int
    geoid_undulation_m: float | None
    vertical_placement_status: str


def build_prism(polygons: list[Polygon], base_z_m: float, top_z_m: float,
                origin, axes) -> tuple[list, list]:
    """LOD1 prism for all components including exterior AND inner-ring walls."""
    positions: list = []
    normals: list = []
    if not math.isfinite(base_z_m) or not math.isfinite(top_z_m) or top_z_m <= base_z_m:
        raise ValueError("invalid building height/elevation")

    def emit(a, b, c):
        n = norm(cross(sub(b, a), sub(c, a)))
        positions.extend((a, b, c))
        normals.extend((n, n, n))

    for poly in polygons:
        roof_triangles = triangulate_polygon(poly, origin, axes)
        local = local_polygon(poly, origin, axes)
        for tri in roof_triangles:
            a, b, c = tri
            if signed_area_2d((a, b, c)) < 0:
                b, c = c, b
            emit((a[0], a[1], top_z_m), (b[0], b[1], top_z_m),
                 (c[0], c[1], top_z_m))
            emit((c[0], c[1], base_z_m), (b[0], b[1], base_z_m),
                 (a[0], a[1], base_z_m))

        # orient(...,sign=+1) guarantees CCW exterior and CW holes.
        # Both rings have empty/outside region to their right.
        for line in (local.exterior, *local.interiors):
            pts = list(line.coords)[:-1]
            for i, (x0, y0) in enumerate(pts):
                x1, y1 = pts[(i + 1) % len(pts)]
                p00, p01 = (x0, y0, base_z_m), (x0, y0, top_z_m)
                p10, p11 = (x1, y1, base_z_m), (x1, y1, top_z_m)
                emit(p00, p10, p11)
                emit(p00, p11, p01)
    return positions, normals


def pad4(data: bytes, fill: bytes = b"\0") -> bytes:
    return data + fill * ((4 - len(data) % 4) % 4)


def glb(positions, normals_list, base_color) -> bytes:
    pos_bin = b"".join(struct.pack("<3f", *v) for v in positions)
    nrm_bin = b"".join(struct.pack("<3f", *v) for v in normals_list)
    binary = pad4(pos_bin + nrm_bin)
    lo = [min(v[i] for v in positions) for i in range(3)]
    hi = [max(v[i] for v in positions) for i in range(3)]
    doc = {
        "asset": {"version": "2.0", "generator": GENERATOR},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        # Z-up ENU -> Y-up glTF, same convention as the terrain converter.
        "nodes": [{"mesh": 0, "matrix": [1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1]}],
        "meshes": [{"primitives": [{
            "attributes": {"POSITION": 0, "NORMAL": 1},
            "mode": 4,
            "material": 0,
        }]}],
        "materials": [{"pbrMetallicRoughness": {
            "baseColorFactor": base_color,
            "metallicFactor": 0.0,
            "roughnessFactor": 0.9,
        }}],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(pos_bin), "target": 34962},
            {"buffer": 0, "byteOffset": len(pos_bin), "byteLength": len(nrm_bin), "target": 34962},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(positions),
             "type": "VEC3", "min": lo, "max": hi},
            {"bufferView": 1, "componentType": 5126, "count": len(normals_list),
             "type": "VEC3"},
        ],
    }
    js = pad4(json.dumps(doc, separators=(",", ":")).encode("utf-8"), b" ")
    cj = struct.pack("<I4s", len(js), b"JSON") + js
    cb = struct.pack("<I4s", len(binary), b"BIN\0") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(cj) + len(cb)) + cj + cb


def build_pitched_roof_prism(
    polygons: list[Polygon],
    base_z_m: float,
    eave_z_m: float,
    ridge_height_m: float,
    origin,
    axes,
    roof_shape: str = "gabled",
    uv_scale_m: float = 4.0,
) -> dict[str, list]:
    """Build LoD2-ready extruded walls + pitched/flat roof with meter-scaled UVs."""
    if not math.isfinite(base_z_m) or not math.isfinite(eave_z_m) or eave_z_m <= base_z_m:
        raise ValueError("invalid building eave elevation")
    if not math.isfinite(ridge_height_m) or ridge_height_m < 0.0:
        raise ValueError("invalid roof ridge height")

    wall_pos, wall_nrm, wall_uv = [], [], []
    roof_pos, roof_nrm, roof_uv = [], [], []

    def emit(target_pos, target_nrm, target_uv, a, b, c, uva, uvb, uvc):
        n = norm(cross(sub(b, a), sub(c, a)))
        target_pos.extend((a, b, c))
        target_nrm.extend((n, n, n))
        target_uv.extend((uva, uvb, uvc))

    for poly in polygons:
        local = local_polygon(poly, origin, axes)
        # Walls + base cap
        for line in (local.exterior, *local.interiors):
            pts = list(line.coords)[:-1]
            u_acc = 0.0
            h_m = eave_z_m - base_z_m
            v_top = h_m / uv_scale_m
            for i, (x0, y0) in enumerate(pts):
                x1, y1 = pts[(i + 1) % len(pts)]
                seg_len = math.hypot(x1 - x0, y1 - y0)
                u0 = u_acc / uv_scale_m
                u1 = (u_acc + seg_len) / uv_scale_m
                u_acc += seg_len
                p00, p01 = (x0, y0, base_z_m), (x0, y0, eave_z_m)
                p10, p11 = (x1, y1, base_z_m), (x1, y1, eave_z_m)
                emit(wall_pos, wall_nrm, wall_uv, p00, p10, p11, (u0, 0.0), (u1, 0.0), (u1, v_top))
                emit(wall_pos, wall_nrm, wall_uv, p00, p11, p01, (u0, 0.0), (u1, v_top), (u0, v_top))

        # Roof geometry (pitched ridge along principal bounding axis when ridge_height_m > 0)
        roof_triangles = triangulate_polygon(poly, origin, axes)
        if roof_shape == "flat" or ridge_height_m == 0.0 or len(local.interiors) > 0:
            for tri in roof_triangles:
                a, b, c = tri
                if signed_area_2d((a, b, c)) < 0:
                    b, c = c, b
                emit(
                    roof_pos, roof_nrm, roof_uv,
                    (a[0], a[1], eave_z_m), (b[0], b[1], eave_z_m), (c[0], c[1], eave_z_m),
                    (a[0] / uv_scale_m, a[1] / uv_scale_m),
                    (b[0] / uv_scale_m, b[1] / uv_scale_m),
                    (c[0] / uv_scale_m, c[1] / uv_scale_m),
                )
        else:
            minx, miny, maxx, maxy = local.bounds
            cx, cy = (minx + maxx) * 0.5, (miny + maxy) * 0.5
            span_x, span_y = max(maxx - minx, 1e-3), max(maxy - miny, 1e-3)
            peak_z = eave_z_m + ridge_height_m
            pts = list(local.exterior.coords)[:-1]
            # Project each perimeter vertex toward center ridge line
            def ridge_pt(x: float, y: float) -> tuple[float, float, float]:
                if roof_shape == "hipped":
                    inset = 0.35
                    rx = cx + (x - cx) * (1.0 - inset) if span_x >= span_y else cx
                    ry = cy if span_x >= span_y else cy + (y - cy) * (1.0 - inset)
                    return (rx, ry, peak_z)
                return (x, cy, peak_z) if span_x >= span_y else (cx, y, peak_z)

            for i, (x0, y0) in enumerate(pts):
                x1, y1 = pts[(i + 1) % len(pts)]
                e0 = (x0, y0, eave_z_m)
                e1 = (x1, y1, eave_z_m)
                r0 = ridge_pt(x0, y0)
                r1 = ridge_pt(x1, y1)
                emit(
                    roof_pos, roof_nrm, roof_uv,
                    e0, e1, r1,
                    (e0[0] / uv_scale_m, e0[1] / uv_scale_m),
                    (e1[0] / uv_scale_m, e1[1] / uv_scale_m),
                    (r1[0] / uv_scale_m, r1[1] / uv_scale_m),
                )
                emit(
                    roof_pos, roof_nrm, roof_uv,
                    e0, r1, r0,
                    (e0[0] / uv_scale_m, e0[1] / uv_scale_m),
                    (r1[0] / uv_scale_m, r1[1] / uv_scale_m),
                    (r0[0] / uv_scale_m, r0[1] / uv_scale_m),
                )

    return {
        "wall_positions": wall_pos,
        "wall_normals": wall_nrm,
        "wall_uvs": wall_uv,
        "roof_positions": roof_pos,
        "roof_normals": roof_nrm,
        "roof_uvs": roof_uv,
    }


def glb_detailed(
    mesh_data: dict[str, list],
    wall_color: list[float] | None = None,
    roof_color: list[float] | None = None,
) -> bytes:
    """Encode multi-material glTF 2.0 binary with separate wall/roof PBR materials & UVs."""
    wall_color = wall_color or [0.76, 0.72, 0.65, 1.0]
    roof_color = roof_color or [0.26, 0.30, 0.36, 1.0]
    all_pos = mesh_data["wall_positions"] + mesh_data["roof_positions"]
    all_nrm = mesh_data["wall_normals"] + mesh_data["roof_normals"]
    all_uv = mesh_data["wall_uvs"] + mesh_data["roof_uvs"]
    wall_count = len(mesh_data["wall_positions"])
    roof_count = len(mesh_data["roof_positions"])

    w_pos_bin = b"".join(struct.pack("<3f", *v) for v in mesh_data["wall_positions"])
    w_nrm_bin = b"".join(struct.pack("<3f", *v) for v in mesh_data["wall_normals"])
    w_uv_bin = b"".join(struct.pack("<2f", *v) for v in mesh_data["wall_uvs"])
    r_pos_bin = b"".join(struct.pack("<3f", *v) for v in mesh_data["roof_positions"])
    r_nrm_bin = b"".join(struct.pack("<3f", *v) for v in mesh_data["roof_normals"])
    r_uv_bin = b"".join(struct.pack("<2f", *v) for v in mesh_data["roof_uvs"])

    chunks = [w_pos_bin, w_nrm_bin, w_uv_bin, r_pos_bin, r_nrm_bin, r_uv_bin]
    offsets = []
    cur = 0
    for c in chunks:
        offsets.append(cur)
        cur += len(c)
    binary = pad4(b"".join(chunks))

    w_lo = [min(v[i] for v in mesh_data["wall_positions"]) for i in range(3)]
    w_hi = [max(v[i] for v in mesh_data["wall_positions"]) for i in range(3)]
    r_lo = [min(v[i] for v in mesh_data["roof_positions"]) for i in range(3)]
    r_hi = [max(v[i] for v in mesh_data["roof_positions"]) for i in range(3)]

    doc = {
        "asset": {"version": "2.0", "generator": GENERATOR},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "matrix": [1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1]}],
        "meshes": [{
            "primitives": [
                {"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}, "mode": 4, "material": 0},
                {"attributes": {"POSITION": 3, "NORMAL": 4, "TEXCOORD_0": 5}, "mode": 4, "material": 1},
            ]
        }],
        "materials": [
            {"name": "tsm-wall-pbr", "pbrMetallicRoughness": {"baseColorFactor": wall_color, "metallicFactor": 0.05, "roughnessFactor": 0.82}},
            {"name": "tsm-roof-pbr", "pbrMetallicRoughness": {"baseColorFactor": roof_color, "metallicFactor": 0.20, "roughnessFactor": 0.56}},
        ],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": offsets[i], "byteLength": len(chunks[i]), "target": 34962}
            for i in range(6)
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": wall_count, "type": "VEC3", "min": w_lo, "max": w_hi},
            {"bufferView": 1, "componentType": 5126, "count": wall_count, "type": "VEC3"},
            {"bufferView": 2, "componentType": 5126, "count": wall_count, "type": "VEC2"},
            {"bufferView": 3, "componentType": 5126, "count": roof_count, "type": "VEC3", "min": r_lo, "max": r_hi},
            {"bufferView": 4, "componentType": 5126, "count": roof_count, "type": "VEC3"},
            {"bufferView": 5, "componentType": 5126, "count": roof_count, "type": "VEC2"},
        ],
    }
    assert len(all_pos) == len(all_nrm) == len(all_uv)
    js = pad4(json.dumps(doc, separators=(",", ":")).encode("utf-8"), b" ")
    cj = struct.pack("<I4s", len(js), b"JSON") + js
    cb = struct.pack("<I4s", len(binary), b"BIN\0") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(cj) + len(cb)) + cj + cb


def box12(center, half) -> list:
    c, h = center, half
    return [c[0], c[1], c[2],
            h[0], 0.0, 0.0,
            0.0, h[1], 0.0,
            0.0, 0.0, h[2]]


def absolute_transform(origin, axes) -> list:
    e, n, u = axes
    o = origin
    return [e[0], e[1], e[2], 0.0,
            n[0], n[1], n[2], 0.0,
            u[0], u[1], u[2], 0.0,
            o[0], o[1], o[2], 1.0]


def write_hashes(root: Path, files: Iterable[Path]) -> None:
    lines = []
    for p in sorted(files):
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        lines.append(f"{digest}  {p.relative_to(root).as_posix()}\n")
    (root / "SHA256SUMS").write_text("".join(lines))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--geojson", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--extrusion-ft", type=float, default=None,
                    help="Explicit estimated-height fallback ONLY for information-only screenings")
    ap.add_argument("--expected-buildings", type=int, default=None,
                    help="Require exactly N unique source IDs and generated mesh tiles")
    ap.add_argument("--allow-partial-informational", action="store_true",
                    help="Publish visibly incomplete screen-only meshes; never engineering acceptance")
    ap.add_argument("--require-geoid-placement", action="store_true",
                    help="Reject every feature lacking source-declared GEOID18 N and NAVD88 metadata")
    ap.add_argument("--limit", type=int, default=0,
                    help="process only the first N features (deterministic subset for testing)")
    ap.add_argument("--source-url", default="https://gisdata.in.gov/server/rest/services/Hosted/Building_Footprints/FeatureServer/0")
    ap.add_argument("--source-version", default="Indiana Building Footprints 2016-2020")
    args = ap.parse_args()
    if args.extrusion_ft is not None and (not math.isfinite(args.extrusion_ft) or args.extrusion_ft <= 0):
        raise SystemExit("--extrusion-ft must be positive and finite")
    if args.expected_buildings is not None and args.expected_buildings < 1:
        raise SystemExit("--expected-buildings must be positive")

    data = json.loads(args.geojson.read_text())
    features = data.get("features", [])
    # Deterministic order: ascending IGIO object ID.
    def sort_key(ft):
        props = ft.get("properties", {})
        sid = props.get("igioObjectId", props.get("sourceObjectId"))
        return (0, int(sid)) if isinstance(sid, (int, float)) else (1, 0)
    features = sorted(features, key=sort_key)
    if args.limit > 0:
        features = features[:args.limit]
    source_ids = [ft.get("properties", {}).get("igioObjectId", ft.get("properties", {}).get("sourceObjectId")) for ft in features]
    if (any(type(sid) is not int or sid < 0 for sid in source_ids)
            or len(set(source_ids)) != len(source_ids)):
        raise SystemExit("Invalid, missing or duplicate source OBJECTIDs; no mesh acceptance")
    if args.expected_buildings is not None and len(features) != args.expected_buildings:
        raise SystemExit(f"source feature count {len(features)} != {args.expected_buildings}")

    args.out_dir.mkdir(parents=True, exist_ok=True)

    tiles: list[BuildingTile] = []
    paths: list[Path] = []
    skip_reasons: dict[str, str] = {}
    fallback_ids: list[int] = []
    ground_sources: dict[int, str] = {}
    source_lod: dict[int, object] = {}
    for ft in features:
        props = ft.get("properties", {}) or {}
        sid = int(props.get("igioObjectId", props.get("sourceObjectId")))
        polygons = geometry_for_feature(ft.get("geometry"))
        if not polygons:
            skip_reasons[str(sid)] = "UNAVAILABLE_INVALID_FOOTPRINT"
            continue
        elev_ft = ground_elevation_ft(props)
        if elev_ft is None:
            skip_reasons[str(sid)] = (
                "UNAVAILABLE_GROUND_ELEVATION: requires verified NAVD88/ftUS LiDAR ground when DEM missing"
                if props.get("lidarGroundElevM") is not None
                else "UNAVAILABLE_GROUND_ELEVATION"
            )
            continue
        raw_height = props.get("lidarHeightFt")
        provenance = props.get("heightProvenance")
        verified_height = (
            type(raw_height) in (float, int) and math.isfinite(raw_height)
            and 0 < raw_height <= 328
            and props.get("lidarHeightStatus") == "OK"
            and provenance == "DERIVED"
            and props.get("lidarHeightDatum") == "NAVD88"
            and props.get("lidarHeightUnit") == "ftUS"
            and props.get("lidarHeightDatumVerified") is True
        )
        if verified_height:
            height_ft = float(raw_height)
            height_class = provenance
        elif args.extrusion_ft is not None:
            height_ft = args.extrusion_ft
            height_class = "ESTIMATED_FALLBACK_INFORMATIONAL_ONLY"
            fallback_ids.append(sid)
        else:
            skip_reasons[str(sid)] = "UNAVAILABLE_LIDAR_HEIGHT"
            continue

        try:
            geoid_n_m, placement_status = geoid_placement(props)
        except ValueError as exc:
            skip_reasons[str(sid)] = "UNAVAILABLE_GEOID_PLACEMENT: " + str(exc)
            continue
        if args.require_geoid_placement and placement_status != "SOURCE_DECLARED_GEOID18_VISUAL_ONLY":
            skip_reasons[str(sid)] = "UNAVAILABLE_GEOID_PLACEMENT: GEOID18 per-feature separation required"
            continue

        centroid = MultiPolygon(polygons).centroid if len(polygons) > 1 else polygons[0].centroid
        lon0, lat0 = centroid.x, centroid.y
        origin = surface(lon0, lat0)
        axes = enu_basis(lon0, lat0)
        # NGS relation h = H + N; N is signed and must be in metres.
        # This is a nominal visualization correction, not an approved 3D frame transform.
        unit_factor = FTUS_TO_M if placement_status == "SOURCE_DECLARED_GEOID18_VISUAL_ONLY" else FT_TO_M
        base_z_m = elev_ft * unit_factor + geoid_n_m
        top_z_m = base_z_m + height_ft * unit_factor
        try:
            positions, normals_list = build_prism(polygons, base_z_m, top_z_m, origin, axes)
        except ValueError as exc:
            skip_reasons[str(sid)] = "UNAVAILABLE_TOPOLOGY: " + str(exc)
            continue
        if not positions:
            skip_reasons[str(sid)] = "UNAVAILABLE_TRIANGULATION"
            continue

        flooded = is_flooded(props)
        color = COLOR_FLOODED if flooded else COLOR_DRY
        uri = f"{sid}.glb"
        path = args.out_dir / uri
        path.write_bytes(glb(positions, normals_list, color))
        paths.append(path)
        xs = [v[0] for v in positions]
        ys = [v[1] for v in positions]
        zs = [v[2] for v in positions]
        center = ((min(xs) + max(xs)) / 2.0,
                  (min(ys) + max(ys)) / 2.0,
                  (min(zs) + max(zs)) / 2.0)
        half = (max((max(xs) - min(xs)) / 2.0, 0.01),
                max((max(ys) - min(ys)) / 2.0, 0.01),
                max((max(zs) - min(zs)) / 2.0, 0.01))
        tiles.append(BuildingTile(sid, uri, center, half, origin, axes,
                                  flooded, elev_ft, height_ft, height_class,
                                  len(polygons),
                                  geoid_n_m if placement_status == "SOURCE_DECLARED_GEOID18_VISUAL_ONLY" else None,
                                  placement_status))
        ground_sources[sid] = ground_elevation_provenance(props)
        source_lod[sid] = props.get("achievedLod")

    skipped = len(skip_reasons)
    rejected = [{"sourceObjectId": int(source_id), "reason": reason}
                for source_id, reason in sorted(skip_reasons.items(), key=lambda item: int(item[0]))]
    rejection_report = {
        "schemaVersion": "tsm.building-tiles-rejections.v1",
        "sourceFeatureCount": len(features),
        "generatedContentCount": len(tiles),
        "rejectedCount": skipped,
        "rejected": rejected,
        "rejectedSourceObjectIdsAndReasons": rejected,
        "rejectReasonCounts": {reason: sum(row["reason"] == reason for row in rejected)
                               for reason in sorted({row["reason"] for row in rejected})},
    }
    for report_name in ("rejected-buildings.json", "rejected-features.json"):
        (args.out_dir / report_name).write_text(
            json.dumps(rejection_report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.expected_buildings is not None and len(tiles) != args.expected_buildings:
        if not args.allow_partial_informational:
            raise SystemExit(
                f"incomplete source-tied building tiles: {len(tiles)}/{args.expected_buildings}; "
                f"missing={skipped}; see source status; cannot claim exact acceptance"
            )

    if not tiles:
        raise SystemExit("no building tiles generated")

    # Root bounding volume: all tile corners in ECEF -> center + radius box.
    corners = []
    for t in tiles:
        e, n_, u = t.axes
        o = t.origin
        for sx in (-t.half[0], t.half[0]):
            for sy in (-t.half[1], t.half[1]):
                for sz in (-t.half[2], t.half[2]):
                    corners.append((o[0] + e[0] * sx + n_[0] * sy + u[0] * sz,
                                    o[1] + e[1] * sx + n_[1] * sy + u[1] * sz,
                                    o[2] + e[2] * sx + n_[2] * sy + u[2] * sz))
    rc = tuple(sum(p[i] for p in corners) / len(corners) for i in range(3))
    radius = max(math.sqrt(sum((p[i] - rc[i]) ** 2 for i in range(3)))
                 for p in corners)
    root_box = [rc[0], rc[1], rc[2],
                radius, 0.0, 0.0,
                0.0, radius, 0.0,
                0.0, 0.0, radius]

    def child_node(t: BuildingTile) -> dict:
        return {
            "boundingVolume": {"box": box12(t.center, t.half)},
            "geometricError": 0,
            "refine": "REPLACE",
            "transform": absolute_transform(t.origin, t.axes),
            "content": {"uri": t.uri},
            "extras": {"tsm": {
                "sourceObjectId": t.source_id,
                "flooded": t.flooded,
                "groundElevationFtNavd88": t.ground_ft,
                "groundElevationProvenance": ground_sources[t.source_id],
                "lod": 1,
                "renderedLod": 1,
                "geometryClass": "LOD1_PRISM",
                "lidarHeightFt": t.height_ft,
                "heightProvenance": t.height_provenance,
                "geometryComponents": t.component_count,
                "geometryMethod": "all_components_with_hole_walls",
                "sourceLodClassification": source_lod[t.source_id],
                "geoidUndulationM": t.geoid_undulation_m,
                "verticalPlacementStatus": t.vertical_placement_status,
            }},
        }

    root = {
        "boundingVolume": {"box": root_box},
        "geometricError": radius,
        "refine": "REPLACE",
        "children": [child_node(t) for t in tiles],
    }
    tileset = {
        "asset": {"version": "1.1", "extras": {"tsm": {
            "authorityClass": "DERIVED",
            "engineeringUse": False,
            "regulatoryUse": False,
            "sourceObjectIdsReconciled": args.expected_buildings is not None and not skipped,
            "generatedBuildingCount": len(tiles),
            "missingBuildingCount": skipped,
            "heightFallbackCount": len(fallback_ids),
            "geoidAdjustedCount": sum(t.geoid_undulation_m is not None for t in tiles),
            "unverifiedVerticalPlacementCount": sum(t.geoid_undulation_m is None for t in tiles),
            "geodeticAlignmentEngineeringVerified": False,
        }}},
        "geometricError": radius,
        "root": root,
    }
    (args.out_dir / "tileset.json").write_text(
        json.dumps(tileset, indent=2) + "\n")

    geojson_sha = hashlib.sha256(args.geojson.read_bytes()).hexdigest()
    manifest = {
        "schemaVersion": "1.0.0",
        "artifactId": "tsm-buildings-3d-tiles-lod1",
        "format": "OGC 3D Tiles 1.1 + glTF 2.0 GLB",
        "source": {
            "sourceUrl": args.source_url,
            "sourceVersionOrEffectiveDate": args.source_version,
            "sourceId": "indiana-building-footprints-2016-2020",
            "sourceFeatureCount": len(features),
        },
        "input": {
            "geojsonSha256": geojson_sha,
            "featureCount": len(features),
            "tileCount": len(tiles),
            "skipped": skipped,
            "skippedBySourceObjectId": skip_reasons,
            "screeningFallbackObjectIds": fallback_ids,
            "heightSources": {key: sum(t.height_provenance == key for t in tiles)
                              for key in ("OBSERVED", "DERIVED", "ESTIMATED_FALLBACK_INFORMATIONAL_ONLY")},
            "rejectedReport": "rejected-buildings.json",
            "measuredHeightCount": sum(t.height_provenance in ("OBSERVED", "DERIVED") for t in tiles),
            "explicitScreeningEstimateCount": len(fallback_ids),
            "geoidDeclaredCount": sum(t.geoid_undulation_m is not None for t in tiles),
            "unverifiedVerticalPlacementObjectIds": [t.source_id for t in tiles if t.geoid_undulation_m is None],
        },
        "transformation": (
            "IGIO complete polygon components and holes -> topology-verified Delaunay/clipped "
            "triangulation -> flat-shaded LOD1 prism from LiDAR height provenance in a "
            "tile-local ENU frame; WGS84 ellipsoid surface horizontal placement; "
            "per-feature source-declared GEOID18 N applied to NAVD88 ground as h = H + N "
            "when present, otherwise explicitly unverified NAVD88-as-ellipsoid preview. "
            "NAD83(2011)-to-WGS84 horizontal frame and source geoid grid interpolation "
            "are NOT independently verified. Estimated fallbacks require explicit "
            "--extrusion-ft; never survey-grade."
        ),
        "parameters": {
            "extrusionFallbackFt": args.extrusion_ft,
            "extrusionEstimated": bool(fallback_ids),
            "actualHeightSource": "DERIVED Indiana 2020 West QL2 COPC per-feature lidarHeightFt with source-verified NAVD88/GEOID12B metadata",
            "renderedGeometryLod": 1,
            "renderedGeometryClass": "LOD1_PRISM",
            "footprintGeometry": "authoritative IGIO LiDAR-derived polygon",
            "elevationSource": "IGIO footprint joined to committed Posey 3DEP-derived DEM",
            "geoidPlacementRequired": args.require_geoid_placement,
            "geoidAdjustedObjectIds": [t.source_id for t in tiles if t.geoid_undulation_m is not None],
            "geoidVerifiedByIndependentGridSampling": False,
            "horizontalReferenceFrameTransformationVerified": False,
            "colorFlooded": COLOR_FLOODED,
            "colorDry": COLOR_DRY,
        },
        "softwareVersion": GENERATOR,
        "authorityClass": "DERIVED",
        "engineeringUse": False,
        "regulatoryUse": False,
        "tileCount": len(tiles),
        "deterministic": True,
        "content": sorted(p.relative_to(args.out_dir).as_posix() for p in paths),
    }
    (args.out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n")
    write_hashes(args.out_dir,
                 paths + [args.out_dir / "tileset.json",
                          args.out_dir / "manifest.json"])
    print(f"generated {len(tiles)} GLBs; skipped={skipped}; out={args.out_dir}")


if __name__ == "__main__":
    main()
