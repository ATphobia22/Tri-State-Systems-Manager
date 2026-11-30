#!/usr/bin/env python3
"""Acquire USGS WBD HUC12 units and derive upstream drainage scope to Ohio/Wabash.

The result is a hydrologic subwatershed acquisition scope, not a floodplain,
regulatory boundary, calibrated model, or survey. It uses exact geometry
intersections to seed mainstem HUC12s and the official ToHUC relation to include
all upstream HUC12 units present inside the tri-state county query extent.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import urllib.parse
import urllib.request
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from shapely.geometry import shape
from shapely.ops import unary_union

WBD_HUC12_LAYER = "https://hydrowfs.nationalmap.gov/arcgis/rest/services/wbd/FeatureServer/6"
PAGE_SIZE = 2000
MAX_RESPONSE_BYTES = 40 * 1024 * 1024


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_geojson(path: Path, label: str) -> list[dict[str, Any]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {label} GeoJSON: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection" or not isinstance(payload.get("features"), list):
        raise ValueError(f"{label} must be a GeoJSON FeatureCollection")
    if not payload["features"]:
        raise ValueError(f"{label} FeatureCollection is empty")
    return payload["features"]


def verify_manifest(path: Path, data_path: Path, expected_authority: str) -> dict[str, Any]:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    for key in ("authority", "dataset_id", "source_uri", "publication_date", "retrieved_at", "horizontal_crs", "sha256", "license"):
        if not manifest.get(key):
            raise ValueError(f"source manifest missing {key}")
    if manifest["authority"] != expected_authority:
        raise ValueError(f"expected {expected_authority} source manifest")
    if manifest["horizontal_crs"] != "EPSG:4326":
        raise ValueError("source geometry must be normalized to EPSG:4326")
    if not str(manifest["source_uri"]).startswith("https://"):
        raise ValueError("source URI must use HTTPS")
    actual = sha256_file(data_path)
    if actual != manifest["sha256"]:
        raise ValueError(f"source checksum mismatch for {data_path}")
    return manifest


def fetch_json(url: str, form: dict[str, str] | None = None) -> dict[str, Any]:
    data = urllib.parse.urlencode(form).encode("utf-8") if form is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": "TSM-Ohio-Wabash-WBD/1.0", "Content-Type": "application/x-www-form-urlencoded"},
        method="POST" if data is not None else "GET",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("WBD service response exceeded the configured byte limit")
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("WBD service returned a non-object response")
    if payload.get("error"):
        error = payload["error"]
        raise ValueError(f"WBD service error {error.get('code')}: {error.get('message')}")
    return payload


def query_huc12(county_union: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    metadata = fetch_json(WBD_HUC12_LAYER + "?f=pjson")
    fields = {item.get("name") for item in metadata.get("fields", []) if isinstance(item, dict)}
    required = {"huc12", "tohuc", "tnmid", "name", "states", "hutype", "humod", "areasqkm", "globalid"}
    missing = sorted(required - fields)
    if missing:
        raise ValueError(f"USGS WBD HUC12 layer missing fields: {', '.join(missing)}")
    if metadata.get("geometryType") != "esriGeometryPolygon":
        raise ValueError("USGS WBD HUC12 layer geometry type is not polygon")
    if metadata.get("sourceSpatialReference", {}).get("latestWkid") != 4326:
        raise ValueError("USGS WBD HUC12 layer source CRS is not EPSG:4326")

    # The envelope is a server-side candidate filter only; exact polygon intersection is applied locally below.
    geometry = json.dumps(county_union.envelope.__geo_interface__, separators=(",", ":"))
    features: list[dict[str, Any]] = []
    offset = 0
    while True:
        params = {
            "where": "1=1",
            "geometry": geometry,
            "geometryType": "esriGeometryPolygon",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "objectid,tnmid,metasourceid,sourcedatadesc,sourceoriginator,sourcefeatureid,loaddate,referencegnis_ids,areaacres,areasqkm,states,huc12,name,hutype,humod,tohuc,noncontributingareaacres,noncontributingareasqkm,globalid",
            "returnGeometry": "true",
            "outSR": "4326",
            "f": "geojson",
            "resultOffset": str(offset),
            "resultRecordCount": str(PAGE_SIZE),
            "orderByFields": "objectid",
        }
        payload = fetch_json(WBD_HUC12_LAYER + "/query", params)
        page = payload.get("features")
        if not isinstance(page, list):
            raise ValueError("WBD query omitted the feature array")
        features.extend(page)
        if not payload.get("exceededTransferLimit", False):
            break
        if not page:
            raise ValueError("WBD reported exceededTransferLimit with an empty page")
        offset += len(page)
        if offset > 100_000:
            raise ValueError("WBD pagination exceeded the HUC12 safety limit")
    features = [
        feature for feature in features
        if isinstance(feature.get("geometry"), dict)
        and shape(feature["geometry"]).intersects(county_union)
    ]
    if not features:
        raise ValueError("USGS WBD returned no exact HUC12 polygon intersections with the tri-state county area")
    return features, metadata


def build_upstream_corridor(
    wbd_features: list[dict[str, Any]],
    mainstem_features: list[dict[str, Any]],
) -> dict[str, Any]:
    hucs: dict[str, dict[str, Any]] = {}
    geometries: dict[str, Any] = {}
    for index, feature in enumerate(wbd_features):
        props = feature.get("properties")
        geometry = feature.get("geometry")
        if not isinstance(props, dict) or not isinstance(geometry, dict):
            raise ValueError(f"WBD feature[{index}] missing properties or geometry")
        huc = str(props.get("huc12") or "").strip()
        if len(huc) != 12 or not huc.isdigit():
            raise ValueError(f"WBD feature[{index}] has invalid HUC12")
        if huc in hucs:
            raise ValueError(f"duplicate WBD HUC12 {huc}")
        polygon = shape(geometry)
        if polygon.is_empty or not polygon.is_valid or polygon.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"WBD HUC12 {huc} has invalid polygon geometry")
        tohuc = str(props.get("tohuc") or "").strip()
        if tohuc and tohuc != "000000000000" and (len(tohuc) != 12 or not tohuc.isdigit()):
            raise ValueError(f"WBD HUC12 {huc} has invalid downstream ToHUC {tohuc}")
        hucs[huc] = props
        geometries[huc] = polygon

    river_lines: dict[str, list[Any]] = defaultdict(list)
    for index, feature in enumerate(mainstem_features):
        props = feature.get("properties")
        geometry = feature.get("geometry")
        if not isinstance(props, dict) or not isinstance(geometry, dict):
            raise ValueError(f"mainstem feature[{index}] missing properties or geometry")
        river = str(props.get("river_name") or "").strip()
        if river not in ("Ohio River", "Wabash River"):
            continue
        if props.get("source_class") not in ("EDH", "NHD_LEGACY"):
            raise ValueError(f"mainstem feature[{index}] has an invalid source class")
        line = shape(geometry)
        if line.is_empty or not line.is_valid or line.geom_type not in ("LineString", "MultiLineString"):
            raise ValueError(f"mainstem feature[{index}] has invalid line geometry")
        river_lines[river].append(line)
    if not river_lines["Ohio River"] or not river_lines["Wabash River"]:
        raise ValueError("both Ohio River and Wabash River mainstem geometry are required")
    river_unions = {name: unary_union(parts) for name, parts in river_lines.items()}

    seeds: dict[str, set[str]] = defaultdict(set)
    for huc, polygon in geometries.items():
        for river, line in river_unions.items():
            if polygon.intersects(line):
                seeds[huc].add(river)
    if not seeds:
        raise ValueError("no HUC12 polygons intersect the supplied Ohio/Wabash mainstems")

    upstream: dict[str, list[str]] = defaultdict(list)
    for huc, props in hucs.items():
        downstream = str(props.get("tohuc") or "").strip()
        if downstream in hucs:
            upstream[downstream].append(huc)

    selected = set(seeds)
    queue = deque(seeds)
    while queue:
        downstream_huc = queue.popleft()
        for upstream_huc in upstream.get(downstream_huc, []):
            if upstream_huc not in selected:
                selected.add(upstream_huc)
                queue.append(upstream_huc)

    # The directed ToHUC graph must be acyclic within the selected closure.
    visiting: set[str] = set()
    visited: set[str] = set()
    def visit(huc: str) -> None:
        if huc in visiting:
            raise ValueError(f"cycle detected in WBD ToHUC graph at {huc}")
        if huc in visited:
            return
        visiting.add(huc)
        downstream = str(hucs[huc].get("tohuc") or "").strip()
        if downstream in selected:
            visit(downstream)
        visiting.remove(huc)
        visited.add(huc)
    for huc in sorted(selected):
        visit(huc)

    selected_features = []
    for huc in sorted(selected):
        props = hucs[huc]
        selected_features.append({
            "type": "Feature",
            "properties": {
                "HUC12": huc,
                "name": props.get("name"),
                "tohuc": props.get("tohuc"),
                "tnmid": props.get("tnmid"),
                "globalid": props.get("globalid"),
                "states": props.get("states"),
                "hu_type": props.get("hutype"),
                "hu_mod": props.get("humod"),
                "area_sqkm": props.get("areasqkm"),
                "noncontributing_area_sqkm": props.get("noncontributingareasqkm"),
                "load_date": props.get("loaddate"),
                "corridor_relation": "MAINSTEM_INTERSECT" if huc in seeds else "UPSTREAM_DRAINAGE_TO_MAINSTEM",
                "mainstem_rivers": sorted(seeds[huc]) if huc in seeds else [],
            },
            "geometry": geometries[huc].__geo_interface__,
        })

    return {
        "schema": "tsm-ohio-wabash-wbd-huc12-corridor-v1",
        "status": "CANDIDATE_TRI_STATE_DRAINAGE_CATCHMENT_SCOPE",
        "method": "exact HUC12 polygon/mainstem intersection seeds plus transitive upstream closure through official WBD ToHUC links",
        "source_huc12_feature_count": len(wbd_features),
        "mainstem_seed_huc12_count": len(seeds),
        "selected_huc12_count": len(selected_features),
        "mainstem_seed_huc12": sorted(seeds),
        "selected_huc12": selected_features,
        "limitations": [
            "WBD HUC12 units are regional watershed boundaries, not surveyed floodplain or parcel-level drainage boundaries.",
            "Only upstream units present in the queried tri-state county area are included; cross-border HUC12 polygons may extend beyond the three states.",
            "ToHUC connectivity is a regional drainage relation and does not replace reach-scale hydraulic connectivity or calibrated HEC-RAS geometry.",
            "WBD service metadata warns that data may not represent current local conditions and are not intended for site-specific regulatory determinations.",
            "This candidate scope does not authorize engineering or regulatory use."
        ],
        "publication_eligible": False,
        "engineering_use": False,
        "regulatory_use": False,
    }


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".part", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def acquire(county_path: Path, county_manifest_path: Path, river_path: Path, river_manifest_path: Path, output: Path) -> dict[str, Any]:
    county_manifest = verify_manifest(county_manifest_path, county_path, "US_CENSUS_BUREAU")
    river_manifest = verify_manifest(river_manifest_path, river_path, "USGS")
    county_features = load_geojson(county_path, "county")
    river_features = load_geojson(river_path, "mainstem")
    county_polygons = []
    for index, feature in enumerate(county_features):
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict):
            raise ValueError(f"county feature[{index}] missing geometry")
        polygon = shape(geometry)
        if polygon.is_empty or not polygon.is_valid:
            raise ValueError(f"county feature[{index}] has invalid polygon")
        county_polygons.append(polygon)
    county_union = unary_union(county_polygons)
    wbd_features, wbd_metadata = query_huc12(county_union)
    scope = build_upstream_corridor(wbd_features, river_features)
    retrieved_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    raw_fc = {"type": "FeatureCollection", "name": "usgs-wbd-huc12-tristate-query", "features": wbd_features}
    selected_fc = {"type": "FeatureCollection", "name": "tsm-ohio-wabash-upstream-huc12-scope", "features": scope["selected_huc12"]}
    raw_bytes = (json.dumps(raw_fc, separators=(",", ":"), sort_keys=True) + "\n").encode()
    selected_bytes = (json.dumps(selected_fc, separators=(",", ":"), sort_keys=True) + "\n").encode()
    raw_hash, selected_hash = hashlib.sha256(raw_bytes).hexdigest(), hashlib.sha256(selected_bytes).hexdigest()
    manifest = {
        "authority": "USGS",
        "dataset_id": "USGS_WBD_HUC12_FeatureServer_Layer6",
        "source_uri": WBD_HUC12_LAYER + "/query",
        "publication_date": "2026-10 service refresh; underlying per-feature load dates retained",
        "retrieved_at": retrieved_at,
        "horizontal_crs": "EPSG:4326",
        "sha256": raw_hash,
        "license": "USGS public domain; source limitations apply",
        "feature_count": len(wbd_features),
        "selected_feature_count": scope["selected_huc12_count"],
        "source_service_copyright": wbd_metadata.get("copyrightText"),
        "source_service_description": wbd_metadata.get("description"),
        "county_input_sha256": county_manifest["sha256"],
        "mainstem_input_sha256": river_manifest["sha256"],
    }
    output.mkdir(parents=True, exist_ok=True)
    write_atomic(output / "wbd-huc12-tristate-candidate.geojson", raw_bytes)
    write_atomic(output / "wbd-huc12-tristate-candidate.source.json", (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
    write_atomic(output / "ohio-wabash-upstream-huc12-scope.geojson", selected_bytes)
    write_atomic(output / "ohio-wabash-upstream-huc12-scope.json", (json.dumps(scope, indent=2, sort_keys=True) + "\n").encode())
    receipt = {
        "schema": "tsm-ohio-wabash-wbd-huc12-acquisition-v1",
        "retrieved_at": retrieved_at,
        "candidate_huc12_count": len(wbd_features),
        "mainstem_seed_huc12_count": scope["mainstem_seed_huc12_count"],
        "selected_upstream_huc12_count": scope["selected_huc12_count"],
        "source_huc12_sha256": raw_hash,
        "selected_scope_sha256": selected_hash,
        "status": scope["status"],
        "publication_eligible": False,
        "engineering_use": False,
        "regulatory_use": False,
    }
    write_atomic(output / "wbd-huc12-acquisition-receipt.json", (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode())
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--county-boundaries", type=Path, required=True)
    parser.add_argument("--county-manifest", type=Path, required=True)
    parser.add_argument("--mainstems", type=Path, required=True)
    parser.add_argument("--mainstem-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(acquire(args.county_boundaries, args.county_manifest, args.mainstems, args.mainstem_manifest, args.output), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
