#!/usr/bin/env python3
"""Acquire bounded Mount Vernon IGIO buildings/roads and emit integrity-bound scene.

Only source geodata: no guessed roof heights, elevations, or parcel matches.
The output is an unreviewed visualization derivative until individually validated.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BUILDINGS = "https://gisdata.in.gov/server/rest/services/Hosted/Building_Footprints/FeatureServer/0"
ROADS = "https://gisdata.in.gov/server/rest/services/Hosted/Road_Centerlines_of_Indiana_2024/FeatureServer/0"
DEFAULT_BBOX = (-88.03, 37.87, -87.84, 38.01)  # Discovery AOI, NOT a municipal legal boundary.
MAX_IDS = 100000
BATCH = 250
MAX_RESPONSE_BYTES = 12_000_000
SOURCE_REQUEST_TIMEOUT_SECONDS = 45
MAX_SOURCE_ATTEMPTS = 3
RETRYABLE_HTTP_STATUSES = frozenset({408, 429, 500, 502, 503, 504})


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def query(url: str, params: dict[str, object], *, max_bytes: int = MAX_RESPONSE_BYTES) -> tuple[dict, str]:
    qs = urlencode(params)
    request = Request(url + "/query?" + qs, headers={"User-Agent": "TSM-Government-Scene/1.0", "Accept": "application/json"})
    # Retry bounded, transient transport *and ArcGIS JSON-level 503* failures.
    # Never substitute inferred geometry or accept partial source batches.
    for attempt in range(MAX_SOURCE_ATTEMPTS):
        try:
            with urlopen(request, timeout=SOURCE_REQUEST_TIMEOUT_SECONDS) as response:
                raw = response.read(max_bytes + 1)
        except HTTPError as error:
            if error.code not in RETRYABLE_HTTP_STATUSES or attempt == MAX_SOURCE_ATTEMPTS - 1:
                raise
            sleep(2 ** attempt)
            continue
        except (TimeoutError, ConnectionError, URLError, http.client.HTTPException, OSError):
            if attempt == MAX_SOURCE_ATTEMPTS - 1:
                raise
            sleep(2 ** attempt)
            continue
        if len(raw) > max_bytes:
            raise ValueError("ARCGIS_RESPONSE_TOO_LARGE")
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("ARCGIS_QUERY_FAILED: invalid JSON object")
        if "error" in payload:
            error = payload["error"]
            code = error.get("code") if isinstance(error, dict) else None
            if code in RETRYABLE_HTTP_STATUSES and attempt < MAX_SOURCE_ATTEMPTS - 1:
                sleep(2 ** attempt)
                continue
            raise ValueError(f"ARCGIS_QUERY_FAILED: {str(error)[:200]}")
        return payload, digest(raw)
    raise RuntimeError("ARCGIS_RETRIES_EXHAUSTED")


def valid_bbox(bbox: list[float] | tuple[float, ...]) -> tuple[float, float, float, float]:
    if len(bbox) != 4 or any(not math.isfinite(float(n)) for n in bbox):
        raise ValueError("BBOX_MUST_BE_FOUR_FINITE_NUMBERS")
    west, south, east, north = tuple(float(n) for n in bbox)
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("INVALID_WGS84_BBOX")
    if east - west > 0.5 or north - south > 0.5:
        raise ValueError("AOI_TOO_LARGE_FOR_CITY_SLICE")
    return west, south, east, north


def valid_geometry(geometry: object, kind: str) -> bool:
    if not isinstance(geometry, dict):
        return False
    shapes = {"building": {"Polygon", "MultiPolygon"}, "road": {"LineString", "MultiLineString"}}
    if geometry.get("type") not in shapes[kind]:
        return False
    coords = geometry.get("coordinates")
    if not isinstance(coords, list) or not coords:
        return False
    def walk(node: object) -> list[tuple[float, float]]:
        if isinstance(node, list) and len(node) >= 2 and all(isinstance(x, (float, int)) for x in node[:2]):
            return [(float(node[0]), float(node[1]))]
        if not isinstance(node, list):
            raise ValueError("INVALID_COORDINATES")
        return [point for sub in node for point in walk(sub)]
    try:
        points = walk(coords)
    except (ValueError, TypeError, OverflowError):
        return False
    return bool(points) and all(math.isfinite(x) and math.isfinite(y) and -180 <= x <= 180 and -90 <= y <= 90 for x, y in points)


def collect_layer(kind: str, service: str, bbox: tuple[float, float, float, float]) -> tuple[list[dict], dict]:
    west, south, east, north = bbox
    bounds = f"{west},{south},{east},{north}"
    common = {"geometry": bounds, "geometryType": "esriGeometryEnvelope",
              "spatialRel": "esriSpatialRelIntersects", "inSR": 4326, "where": "1=1"}
    ids_response, ids_hash = query(service, {**common, "returnIdsOnly": "true", "f": "json"})
    ids = ids_response.get("objectIds")
    if not isinstance(ids, list) or any(not isinstance(i, int) for i in ids):
        raise ValueError("ARCGIS_OBJECT_IDS_MISSING")
    ids = sorted(set(ids))
    if len(ids) > MAX_IDS:
        raise ValueError("SCENE_EXCEEDS_FEATURE_LIMIT")
    provenance_batches = [ids_hash]
    seen: set[int] = set()
    results = []

    def fetch_batch(subset: list[int]) -> list[tuple[dict, str, list[int]]]:
        """Split only exhausted transient server failures, retaining exact ID accounting.

        Query already performs bounded retries. Subdivision reduces the load of
        individual ArcGIS FeatureServer requests; no source is substituted.
        """
        try:
            response, response_hash = query(service, {
                "objectIds": ",".join(str(i) for i in subset),
                "outFields": "*", "outSR": 4326, "returnGeometry": "true", "f": "geojson",
            })
        except HTTPError as error:
            if error.code not in RETRYABLE_HTTP_STATUSES or len(subset) <= 1:
                raise
            midpoint = len(subset) // 2
            return fetch_batch(subset[:midpoint]) + fetch_batch(subset[midpoint:])
        return [(response, response_hash, subset)]

    for start in range(0, len(ids), BATCH):
        for response, response_hash, subset in fetch_batch(ids[start:start + BATCH]):
            provenance_batches.append(response_hash)
            if response.get("type") != "FeatureCollection" or not isinstance(response.get("features"), list):
                raise ValueError("ARCGIS_GEOJSON_NOT_A_FEATURE_COLLECTION")
            for feature in response["features"]:
                if not isinstance(feature, dict):
                    raise ValueError("INVALID_ARCGIS_FEATURE")
                props = feature.get("properties")
                if not isinstance(props, dict):
                    raise ValueError("ARCGIS_ATTRIBUTES_MISSING")
                raw_oid = props.get("objectid", props.get("OBJECTID"))
                if isinstance(raw_oid, bool) or not isinstance(raw_oid, int):
                    raise ValueError("ARCGIS_STABLE_OBJECTID_MISSING")
                if raw_oid not in subset or raw_oid in seen:
                    raise ValueError("ARCGIS_OBJECTID_MISMATCH_OR_DUPLICATE")
                if not valid_geometry(feature.get("geometry"), kind):
                    raise ValueError("ARCGIS_GEOMETRY_MISSING_OR_INVALID")
                seen.add(raw_oid)
                identity = f"IGIO:{kind}:{raw_oid}"
                source_hash = digest(canonical(feature))
                name = props.get("st_name", props.get("ST_NAME")) if kind == "road" else None
                source_lidar_year = props.get("lidaryear", props.get("LidarYear")) if kind == "building" else None
                source_county = props.get("county", props.get("County"))
                results.append({
                    "type": "Feature", "id": identity, "geometry": feature["geometry"],
                    "properties": {
                        "tsm_id": identity,
                        "source_objectid": raw_oid,
                        "kind": kind,
                        "name": str(name)[:180] if name is not None else None,
                        "source_lidar_year": str(source_lidar_year)[:32] if source_lidar_year is not None else None,
                        "source_county": str(source_county)[:80] if source_county is not None else None,
                        "height_m": None, "height_status": "NOT_EVIDENCED",
                        "source_url": service, "source_feature_sha256": source_hash,
                        "evidence_status": "SOURCE_OBSERVED_UNREVIEWED",
                        "engineering_approved": False,
                    },
                })
    if len(seen) != len(ids):
        raise ValueError(f"ARCGIS_INCOMPLETE_DOWNLOAD_EXPECTED_{len(ids)}_GOT_{len(seen)}")
    return sorted(results, key=lambda x: x["properties"]["source_objectid"]), {
        "agency": "Indiana Geographic Information Office",
        "dataset": "Indiana Building Footprints 2016-2020" if kind == "building" else "Indiana Road Centerlines 2024",
        "layer_url": service, "layer_id": 0, "source_object_count": len(ids),
        "raw_response_sha256": provenance_batches,
        "source_crs": "EPSG:3857" if kind == "building" else "EPSG:26916",
        "output_crs": "EPSG:4326",
        "acquisition_date": "2016-2020" if kind == "building" else "2024",
        "vertical_datum": "NOT_APPLICABLE_2D",
        "data_use_terms": "PUBLISHER_REFERENCE_USE" if kind == "building" else "PUBLISHER_REQUESTS_ATTRIBUTION",
        "data_use_terms_url": "https://www.arcgis.com/sharing/rest/content/items/" + (
            "384f2d5041a14c34bd9e807c568784da" if kind == "building" else "5d57e7f449d0435891666dc11a7162b1"
        ) + "?f=pjson",
        "approval": "NOT_EVIDENCED",
    }


def build_scene(bbox: tuple[float, float, float, float], build: tuple[list[dict], dict], road: tuple[list[dict], dict]) -> dict:
    return {
        "schema": "tsm.mount-vernon-city-scene.v1",
        "scene_name": "Mount Vernon, Indiana — governmental planimetric context",
        "assembled_at_utc": datetime.now(timezone.utc).isoformat(),
        "aoi_bbox_wgs84": list(bbox),
        "crs": "EPSG:4326", "vertical_datum": "NOT_ESTABLISHED_FOR_GEOMETRY",
        "accuracy_claim": "REFERENCE_ONLY_NOT_SURVEY_OR_ENGINEERING",
        "terrain": {"status": "EXTERNAL_EXISTING_TSM_TERRAIN_LAYER", "height_datum": "MUST_BE_VERIFIED_SEPARATELY"},
        "sources": {"buildings": build[1], "roads": road[1]},
        "buildings": {"type": "FeatureCollection", "features": build[0]},
        "roads": {"type": "FeatureCollection", "features": road[0]},
    }


def write_scene(scene: dict, destination: Path) -> tuple[Path, Path]:
    destination.mkdir(parents=True, exist_ok=True)
    payload = canonical(scene)
    scene_file = destination / "scene.json"
    receipt_file = destination / "scene.receipt.json"
    # Write receipt AFTER full scene data. No false cryptographic claim for server responses.
    scene_file.write_bytes(payload)
    receipt = {
        "schema": "tsm.mount-vernon-city-receipt.v1",
        "scene_path": "./scene.json",
        "sha256": digest(payload),
        "byte_length": len(payload),
        "feature_counts": {"buildings": len(scene["buildings"]["features"]), "roads": len(scene["roads"]["features"])},
        "review": "NOT_EVIDENCED",
        "regulatory_approval": False,
    }
    receipt_file.write_bytes(canonical(receipt))
    return scene_file, receipt_file


def collect_buildings_from_snapshot(
    snapshot_path: Path,
    bbox: tuple[float, float, float, float],
    snapshot_version: str = "2026-10-06T00:00:00Z",
) -> tuple[list[dict], dict]:
    west, south, east, north = bbox
    raw_bytes = snapshot_path.read_bytes()
    snapshot_sha = digest(raw_bytes)
    doc = json.loads(raw_bytes.decode("utf-8"))
    results: list[dict] = []
    seen: set[int] = set()
    for feature in doc.get("features", []):
        if not isinstance(feature, dict):
            continue
        geom = feature.get("geometry")
        if not valid_geometry(geom, "building"):
            continue
        coords = geom["coordinates"]
        ring = coords[0] if geom["type"] == "Polygon" else coords[0][0]
        if not any(west <= pt[0] <= east and south <= pt[1] <= north for pt in ring):
            continue
        props = feature.get("properties", {})
        raw_oid = props.get("igioObjectId", props.get("objectid"))
        if isinstance(raw_oid, bool) or not isinstance(raw_oid, int) or raw_oid in seen:
            continue
        seen.add(raw_oid)
        identity = f"IGIO:building:{raw_oid}"
        results.append({
            "type": "Feature",
            "id": identity,
            "geometry": geom,
            "properties": {
                "tsm_id": identity,
                "source_objectid": raw_oid,
                "kind": "building",
                "name": None,
                "source_lidar_year": str(props.get("lidaryear", ""))[:32] or None,
                "source_county": str(props.get("county", "Posey"))[:80],
                "height_m": None,
                "height_status": "NOT_EVIDENCED",
                "source_url": BUILDINGS,
                "source_feature_sha256": digest(canonical(feature)),
                "evidence_status": "VERIFIED_TIMESTAMPED_SNAPSHOT",
                "snapshot_version": snapshot_version,
                "engineering_approved": False,
            },
        })
    results.sort(key=lambda x: x["properties"]["source_objectid"])
    return results, {
        "agency": "Indiana Geographic Information Office",
        "dataset": "Indiana Building Footprints 2016-2020",
        "layer_url": BUILDINGS,
        "layer_id": 0,
        "source_object_count": len(results),
        "raw_response_sha256": [snapshot_sha],
        "snapshot_version": snapshot_version,
        "snapshot_sha256": snapshot_sha,
        "source_crs": "EPSG:3857",
        "output_crs": "EPSG:4326",
        "acquisition_date": "2016-2020",
        "vertical_datum": "NOT_APPLICABLE_2D",
        "data_use_terms": "PUBLISHER_REFERENCE_USE",
        "approval": "NOT_EVIDENCED",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bbox", nargs=4, type=float, default=DEFAULT_BBOX, metavar=("WEST", "SOUTH", "EAST", "NORTH"))
    parser.add_argument("--output", type=Path, default=Path("tsm-console/public/mount-vernon-scene"))
    parser.add_argument("--buildings-snapshot", type=Path, help="Optional verified GeoJSON snapshot fallback for buildings")
    parser.add_argument("--snapshot-version", default="2026-10-06T00:00:00Z")
    args = parser.parse_args()
    bbox = valid_bbox(args.bbox)
    used_snapshot = False
    try:
        buildings = collect_layer("building", BUILDINGS, bbox)
    except (HTTPError, URLError, ValueError, RuntimeError, http.client.HTTPException, OSError):
        if not (args.buildings_snapshot and args.buildings_snapshot.is_file()):
            raise
        buildings = collect_buildings_from_snapshot(args.buildings_snapshot, bbox, args.snapshot_version)
        used_snapshot = True
    try:
        roads = collect_layer("road", ROADS, bbox)
    except (HTTPError, URLError, ValueError, RuntimeError, http.client.HTTPException, OSError) as exc:
        if not (used_snapshot or (args.buildings_snapshot and args.buildings_snapshot.is_file())):
            raise
        roads = ([], {
            "agency": "Indiana Geographic Information Office",
            "dataset": "Indiana Road Centerlines 2024",
            "layer_url": ROADS,
            "layer_id": 0,
            "source_object_count": 0,
            "raw_response_sha256": [],
            "upstream_status": f"UNAVAILABLE_FALLBACK: {str(exc)[:180]}",
            "snapshot_version": args.snapshot_version,
            "source_crs": "EPSG:26916",
            "output_crs": "EPSG:4326",
            "acquisition_date": "2024",
            "vertical_datum": "NOT_APPLICABLE_2D",
            "data_use_terms": "PUBLISHER_REQUESTS_ATTRIBUTION",
            "approval": "NOT_EVIDENCED",
        })
    paths = write_scene(build_scene(bbox, buildings, roads), args.output)
    print(json.dumps({"files": [str(p) for p in paths], "buildings": len(buildings[0]), "roads": len(roads[0]),
                      "source_status": "VERIFIED_TIMESTAMPED_SNAPSHOT" if used_snapshot else "OBSERVED_UNREVIEWED",
                      "engineering_use": False}))


if __name__ == "__main__":
    main()
