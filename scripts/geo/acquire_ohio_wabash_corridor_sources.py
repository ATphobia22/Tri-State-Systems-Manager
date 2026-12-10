#!/usr/bin/env python3
"""Acquire 2026 TIGER tri-state county polygons and Ohio/Wabash 3DHP mainstems.

The 3DHP service is mixed vintage. Flowline portions intersecting official EDH
workunit areas are tagged EDH with workunit evidence; portions outside are
tagged NHD_LEGACY. Geometry is clipped to the union of exact IN/IL/KY county
polygons, not a bounding box. This produces a bank-county scope input only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from shapely.geometry import GeometryCollection, LineString, MultiLineString, mapping, shape
from shapely.ops import unary_union

COUNTY_LAYER = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/tigerWMS_ACS2026/MapServer/82"
FLOWLINE_LAYER = "https://3dhp.nationalmap.gov/arcgis/rest/services/usgs_3dhp_all/FeatureServer/50"
EDH_WORKUNIT_LAYER = "https://3dhp.nationalmap.gov/arcgis/rest/services/usgs_3dhp_all/FeatureServer/90"
RIVERS = ("Ohio River", "Wabash River")
STATES = ("17", "18", "21")
PAGE_SIZE = 100
MAX_RESPONSE_BYTES = 25 * 1024 * 1024
NHD_EVIDENCE_ID = "USGS-3DHP-NHD-SUPPLEMENT-OUTSIDE-EDH-WORKUNITS"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def atomic_write(path: Path, data: bytes) -> None:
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


def fetch_json(url: str, timeout: int = 90, form: dict[str, str] | None = None) -> dict[str, Any]:
    data = urllib.parse.urlencode(form).encode("utf-8") if form is not None else None
    headers = {"User-Agent": "TSM-Ohio-Wabash-Corridor/1.0"}
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError(f"ArcGIS response exceeded {MAX_RESPONSE_BYTES} bytes")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"ArcGIS endpoint returned invalid JSON: {url}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"ArcGIS endpoint returned a non-object payload: {url}")
    if payload.get("error"):
        error = payload["error"]
        raise ValueError(f"ArcGIS query error {error.get('code')}: {error.get('message')}")
    return payload


def layer_metadata(layer_url: str, required_fields: set[str], geometry_type: str) -> dict[str, Any]:
    payload = fetch_json(layer_url + "?f=pjson")
    fields = {field.get("name") for field in payload.get("fields", []) if isinstance(field, dict)}
    missing = sorted(required_fields - fields)
    if missing:
        raise ValueError(f"ArcGIS layer {layer_url} missing fields: {', '.join(missing)}")
    if payload.get("geometryType") != geometry_type:
        raise ValueError(f"ArcGIS layer {layer_url} geometry type mismatch")
    return payload


def query_all(layer_url: str, params: dict[str, str]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    offset = 0
    while True:
        page_params = dict(params)
        page_params.update({
            "f": "geojson",
            "returnGeometry": "true",
            "outSR": "4326",
            "resultOffset": str(offset),
            "resultRecordCount": str(PAGE_SIZE),
            "orderByFields": "OBJECTID",
        })
        if "geometry" in page_params:
            payload = fetch_json(layer_url + "/query", form=page_params)
        else:
            url = layer_url + "/query?" + urllib.parse.urlencode(page_params)
            payload = fetch_json(url)
        features = payload.get("features")
        if not isinstance(features, list):
            raise ValueError("ArcGIS query response omitted the feature array")
        results.extend(features)
        if not payload.get("exceededTransferLimit", False):
            break
        if not features:
            raise ValueError("ArcGIS reported exceededTransferLimit with an empty page")
        offset += len(features)
        if offset > 2_000_000:
            raise ValueError("ArcGIS pagination exceeded the hard feature safety limit")
    return results


def line_parts(geometry: Any) -> list[LineString]:
    if geometry.is_empty:
        return []
    if geometry.geom_type == "LineString":
        return [geometry] if geometry.length > 0 else []
    if geometry.geom_type == "MultiLineString":
        return [part for part in geometry.geoms if part.length > 0]
    if geometry.geom_type == "GeometryCollection":
        parts: list[LineString] = []
        for part in geometry.geoms:
            parts.extend(line_parts(part))
        return parts
    return []


def to_2d(geometry: Any) -> Any:
    if not getattr(geometry, "has_z", False):
        return geometry
    from shapely.ops import transform
    return transform(lambda x, y, z=None: (x, y), geometry)


def acquire(output: Path) -> dict[str, Any]:
    retrieved_at = utc_now()
    county_meta = layer_metadata(COUNTY_LAYER, {"GEOID", "STATE", "NAME"}, "esriGeometryPolygon")
    flow_meta = layer_metadata(
        FLOWLINE_LAYER,
        {"OBJECTID", "id3dhp", "featuredate", "mainstemid", "gnisid", "gnisidlabel", "featuretype"},
        "esriGeometryPolyline",
    )
    edh_meta = layer_metadata(EDH_WORKUNIT_LAYER, {"OBJECTID"}, "esriGeometryPolygon")

    counties = query_all(COUNTY_LAYER, {
        "where": "STATE IN ('17','18','21')",
        "outFields": "GEOID,STATE,NAME,COUNTY,AREALAND,AREAWATER",
    })
    if not counties:
        raise ValueError("2026 TIGERweb returned no IN/IL/KY county polygons")
    county_geometries = []
    normalized_counties = []
    seen_geoids: set[str] = set()
    for index, feature in enumerate(counties):
        props = feature.get("properties")
        geom_data = feature.get("geometry")
        if not isinstance(props, dict) or not isinstance(geom_data, dict):
            raise ValueError(f"county feature[{index}] missing properties or geometry")
        geoid, state, name = (str(props.get(key, "")).strip() for key in ("GEOID", "STATE", "NAME"))
        if len(geoid) != 5 or not geoid.isdigit() or geoid[:2] != state or state not in STATES:
            raise ValueError(f"county feature[{index}] has invalid GEOID/STATE identity")
        if geoid in seen_geoids:
            raise ValueError(f"duplicate county GEOID {geoid}")
        seen_geoids.add(geoid)
        polygon = shape(geom_data)
        if polygon.is_empty or not polygon.is_valid or polygon.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"county {geoid} has invalid polygon geometry")
        county_geometries.append(polygon)
        normalized_counties.append({
            "type": "Feature",
            "properties": {"GEOID": geoid, "STATE": state, "NAME": name, "source": "2026 TIGERweb Counties layer 82"},
            "geometry": mapping(to_2d(polygon)),
        })
    if not all(any(item["properties"]["STATE"] == state for item in normalized_counties) for state in STATES):
        raise ValueError("2026 county acquisition did not return counties for all three states")
    state_union = unary_union(county_geometries)

    flowlines = query_all(FLOWLINE_LAYER, {
        "where": "gnisidlabel IN ('Ohio River','Wabash River') AND featuretype = 1",
        "outFields": "OBJECTID,id3dhp,featuredate,mainstemid,gnisid,gnisidlabel,featuretype,flowpathid3dhp,hydrosequence,dnhydrosequence,uphydrosequence,levelpath,terminalpath,divergence,streamorder",
    })
    if not flowlines:
        raise ValueError("3DHP returned no named Ohio/Wabash river flowlines")
    edh_fields = {field.get("name") for field in edh_meta.get("fields", []) if isinstance(field, dict)}
    requested_edh_fields = ["OBJECTID"] + [name for name in ("globalid", "edh_wu_name") if name in edh_fields]
    workunits = query_all(EDH_WORKUNIT_LAYER, {
        "where": "1=1",
        "outFields": ",".join(requested_edh_fields),
    })
    workunit_polygons = []
    workunit_ids = []
    for index, feature in enumerate(workunits):
        props = feature.get("properties")
        geom_data = feature.get("geometry")
        if not isinstance(props, dict) or not isinstance(geom_data, dict):
            raise ValueError(f"EDH workunit feature[{index}] missing properties or geometry")
        polygon = shape(geom_data)
        if polygon.is_empty or not polygon.is_valid:
            raise ValueError(f"EDH workunit feature[{index}] has invalid geometry")
        if not polygon.intersects(state_union):
            continue
        identifier = str(props.get("globalid") or props.get("edh_wu_name") or props.get("OBJECTID") or "").strip()
        if not identifier:
            raise ValueError(f"EDH workunit feature[{index}] has no stable evidence identifier")
        workunit_polygons.append(polygon)
        workunit_ids.append(identifier)
    edh_union = unary_union(workunit_polygons) if workunit_polygons else GeometryCollection()

    output_features = []
    seen_source_ids: set[str] = set()
    counts: dict[str, Counter[str]] = {name: Counter() for name in RIVERS}
    for index, feature in enumerate(flowlines):
        props = feature.get("properties")
        geom_data = feature.get("geometry")
        if not isinstance(props, dict) or not isinstance(geom_data, dict):
            raise ValueError(f"flowline feature[{index}] missing properties or geometry")
        river_name = str(props.get("gnisidlabel") or "").strip()
        if river_name not in RIVERS or str(props.get("featuretype")) != "1":
            continue
        source_id = str(props.get("id3dhp") or "").strip()
        if not source_id:
            raise ValueError(f"flowline feature[{index}] has no stable id3dhp")
        if source_id in seen_source_ids:
            raise ValueError(f"duplicate 3DHP flowline id {source_id}")
        seen_source_ids.add(source_id)
        line = shape(geom_data)
        if line.is_empty or not line.is_valid or line.geom_type not in ("LineString", "MultiLineString"):
            raise ValueError(f"flowline {source_id} has invalid line geometry")
        clipped = to_2d(line.intersection(state_union))
        if clipped.is_empty:
            continue
        edh_part = to_2d(clipped.intersection(edh_union)) if workunit_polygons else GeometryCollection()
        legacy_part = to_2d(clipped.difference(edh_union)) if workunit_polygons else clipped
        parts = []
        for source_class, geometry in (("EDH", edh_part), ("NHD_LEGACY", legacy_part)):
            for part_index, part in enumerate(line_parts(geometry)):
                if part.is_empty or not part.is_valid or part.length <= 0:
                    continue
                evidence = sorted({
                    workunit_ids[i] for i, polygon in enumerate(workunit_polygons)
                    if source_class == "EDH" and polygon.intersects(part)
                })
                if source_class == "EDH" and not evidence:
                    raise ValueError(f"EDH-classified flowline {source_id} lacks workunit evidence")
                evidence_id = ";".join(evidence) if evidence else NHD_EVIDENCE_ID
                parts.append({
                    "type": "Feature",
                    "properties": {
                        "river_name": river_name,
                        "source_feature_id": f"{source_id}:{source_class}:{part_index}",
                        "source_class": source_class,
                        "source_evidence_id": evidence_id,
                        "source_id3dhp": source_id,
                        "source_mainstem_id": props.get("mainstemid"),
                        "source_gnis_id": props.get("gnisid"),
                        "source_feature_date": props.get("featuredate"),
                        "source_flowpath_id": props.get("flowpathid3dhp"),
                        "source_hydrosequence": props.get("hydrosequence"),
                        "source_downstream_hydrosequence": props.get("dnhydrosequence"),
                        "source_upstream_hydrosequence": props.get("uphydrosequence"),
                        "source_levelpath": props.get("levelpath"),
                        "source_terminalpath": props.get("terminalpath"),
                        "source_stream_order": props.get("streamorder"),
                    },
                    "geometry": mapping(part),
                })
                counts[river_name][source_class] += 1
        output_features.extend(parts)

    if not output_features:
        raise ValueError("no Ohio/Wabash mainstem geometry intersects the exact tri-state county polygons")
    if not all(sum(counts[name].values()) > 0 for name in RIVERS):
        raise ValueError("the tri-state clip is missing one of the two required river mainstems")

    county_fc = {"type": "FeatureCollection", "name": "tigerweb-2026-in-il-ky-counties", "features": normalized_counties}
    river_fc = {"type": "FeatureCollection", "name": "usgs-3dhp-ohio-wabash-mainstems-in-il-ky", "features": output_features}
    county_bytes = (json.dumps(county_fc, separators=(",", ":"), sort_keys=True) + "\n").encode()
    river_bytes = (json.dumps(river_fc, separators=(",", ":"), sort_keys=True) + "\n").encode()
    county_hash, river_hash = sha256_bytes(county_bytes), sha256_bytes(river_bytes)
    county_uri = COUNTY_LAYER + "/query"
    river_uri = FLOWLINE_LAYER + "/query"
    edh_uri = EDH_WORKUNIT_LAYER + "/query"
    county_manifest = {
        "authority": "US_CENSUS_BUREAU",
        "dataset_id": "TIGERweb_ACS2026_Counties_Layer82",
        "source_uri": county_uri,
        "publication_date": "2026-01-01",
        "retrieved_at": retrieved_at,
        "horizontal_crs": "EPSG:4326",
        "sha256": county_hash,
        "license": "U.S. Census Bureau public geographic data",
        "feature_count": len(normalized_counties),
        "state_fips": list(STATES),
    }
    river_manifest = {
        "authority": "USGS",
        "dataset_id": "USGS_3DHP_All_Flowline_Layer50",
        "source_uri": river_uri,
        "publication_date": "2026 service snapshot; per-feature featuredate retained",
        "retrieved_at": retrieved_at,
        "horizontal_crs": "EPSG:4326",
        "sha256": river_hash,
        "license": "USGS public domain; source limitations apply",
        "feature_count": len(output_features),
        "edh_workunit_source_uri": edh_uri,
        "edh_workunit_source_feature_count": len(workunits),
        "edh_workunit_intersecting_tristate_count": len(workunit_polygons),
        "river_source_class_counts": {name: dict(counts[name]) for name in RIVERS},
        "note": "3DHP service may contain NHD-supplemented legacy features. EDH class is assigned only by intersection with returned EDH workunit polygons; all other clipped portions remain NHD_LEGACY.",
    }
    output.mkdir(parents=True, exist_ok=True)
    atomic_write(output / "tristate-counties-2026.geojson", county_bytes)
    atomic_write(output / "tristate-counties-2026.source.json", (json.dumps(county_manifest, indent=2, sort_keys=True) + "\n").encode())
    atomic_write(output / "ohio-wabash-mainstems.geojson", river_bytes)
    atomic_write(output / "ohio-wabash-mainstems.source.json", (json.dumps(river_manifest, indent=2, sort_keys=True) + "\n").encode())
    receipt = {
        "schema": "tsm-ohio-wabash-corridor-acquisition-v1",
        "status": "ACQUIRED_CANDIDATE_BANK_COUNTY_SCOPE",
        "retrieved_at": retrieved_at,
        "county_count": len(normalized_counties),
        "mainstem_feature_count": len(output_features),
        "edh_workunit_source_feature_count": len(workunits),
        "edh_workunit_intersecting_tristate_count": len(workunit_polygons),
        "river_source_class_counts": river_manifest["river_source_class_counts"],
        "county_sha256": county_hash,
        "mainstem_sha256": river_hash,
        "publication_eligible": False,
        "engineering_use": False,
        "regulatory_use": False,
        "next_command": "python scripts/geo/derive_ohio_wabash_county_scope.py --river-mainstems ohio-wabash-mainstems.geojson --river-manifest ohio-wabash-mainstems.source.json --county-boundaries tristate-counties-2026.geojson --county-manifest tristate-counties-2026.source.json --output ohio-wabash-bank-county-scope.json",
    }
    atomic_write(output / "acquisition-receipt.json", (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode())
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(acquire(args.output), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
