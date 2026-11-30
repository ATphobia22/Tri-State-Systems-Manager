#!/usr/bin/env python3
"""Derive an auditable bank-county index from authoritative Ohio/Wabash mainstem lines.

This tool does not invent a river buffer or claim watershed/corridor completeness.
It selects exact county polygons intersected by supplied, source-identified
mainstem linework. The output is a candidate acquisition scope, not a release gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from shapely.geometry import shape
from shapely.ops import unary_union

RIVER_NAMES = ("Ohio River", "Wabash River")
STATES = {"IN", "IL", "KY"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read valid JSON from {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def validate_source_manifest(path: Path, data_path: Path, role: str) -> dict[str, Any]:
    manifest = load_json(path)
    required = ("authority", "dataset_id", "source_uri", "publication_date",
                "retrieved_at", "horizontal_crs", "sha256", "license")
    missing = [key for key in required if not manifest.get(key)]
    if missing:
        raise ValueError(f"{role} source manifest missing required fields: {', '.join(missing)}")
    if not str(manifest["source_uri"]).startswith("https://"):
        raise ValueError(f"{role} source URI must use HTTPS")
    if manifest["horizontal_crs"] != "EPSG:4326":
        raise ValueError(f"{role} input must be explicitly normalized to EPSG:4326")
    actual = sha256_file(data_path)
    if manifest["sha256"].lower() != actual:
        raise ValueError(f"{role} source SHA-256 mismatch: manifest={manifest['sha256']} actual={actual}")
    return manifest


def feature_collection(path: Path, role: str) -> list[dict[str, Any]]:
    document = load_json(path)
    if document.get("type") != "FeatureCollection" or not isinstance(document.get("features"), list):
        raise ValueError(f"{role} input must be a GeoJSON FeatureCollection")
    crs = document.get("crs")
    if crs is not None:
        name = crs.get("properties", {}).get("name", "") if isinstance(crs, dict) else ""
        if "4326" not in name:
            raise ValueError(f"{role} GeoJSON CRS conflicts with required EPSG:4326")
    if not document["features"]:
        raise ValueError(f"{role} input contains no features")
    return document["features"]


def required_text(properties: dict[str, Any], key: str, label: str) -> str:
    value = properties.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} requires non-empty {key}")
    return value.strip()


def derive_scope(
    rivers_path: Path,
    rivers_manifest_path: Path,
    counties_path: Path,
    counties_manifest_path: Path,
) -> dict[str, Any]:
    river_manifest = validate_source_manifest(rivers_manifest_path, rivers_path, "river")
    county_manifest = validate_source_manifest(counties_manifest_path, counties_path, "county")
    if river_manifest["authority"] != "USGS":
        raise ValueError("river source authority must be USGS")
    if county_manifest["authority"] != "US_CENSUS_BUREAU":
        raise ValueError("county boundary source authority must be US_CENSUS_BUREAU")
    if "2026" not in str(county_manifest["dataset_id"]):
        raise ValueError("county boundary source must identify the 2026 TIGER/Line vintage")

    river_features = feature_collection(rivers_path, "river")
    county_features = feature_collection(counties_path, "county")
    lines: dict[str, list[Any]] = defaultdict(list)
    river_ids: dict[str, list[str]] = defaultdict(list)
    for index, feature in enumerate(river_features):
        props = feature.get("properties")
        if not isinstance(props, dict):
            raise ValueError(f"river feature[{index}] has no properties object")
        river_name = required_text(props, "river_name", f"river feature[{index}]")
        if river_name not in RIVER_NAMES:
            continue
        source_id = required_text(props, "source_feature_id", f"river feature[{index}]")
        source_class = required_text(props, "source_class", f"river feature[{index}]")
        if source_class not in ("EDH", "NHD_LEGACY"):
            raise ValueError(f"river feature[{index}] source_class must be EDH or NHD_LEGACY")
        source_evidence_id = required_text(props, "source_evidence_id", f"river feature[{index}]")
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict):
            raise ValueError(f"river feature[{index}] has no geometry")
        geom = shape(geometry)
        if geom.is_empty or not geom.is_valid or geom.geom_type not in ("LineString", "MultiLineString"):
            raise ValueError(f"river feature[{index}] has invalid or non-linear geometry")
        lines[river_name].append(geom)
        river_ids[river_name].append(source_id)
        lines[river_name][-1] = (lines[river_name][-1], source_class, source_evidence_id)

    missing_rivers = [name for name in RIVER_NAMES if not lines[name]]
    if missing_rivers:
        raise ValueError(f"source mainstem input is missing required rivers: {', '.join(missing_rivers)}")
    for name in RIVER_NAMES:
        if len(river_ids[name]) != len(set(river_ids[name])):
            raise ValueError(f"{name} has duplicate source feature identifiers")

    river_source_classes = {name: {"EDH": 0, "NHD_LEGACY": 0} for name in RIVER_NAMES}
    river_evidence_ids: dict[str, list[str]] = {name: [] for name in RIVER_NAMES}
    normalized_lines: dict[str, list[Any]] = {}
    for name in RIVER_NAMES:
        normalized_lines[name] = []
        for geometry, source_class, evidence_id in lines[name]:
            normalized_lines[name].append(geometry)
            river_source_classes[name][source_class] += 1
            river_evidence_ids[name].append(evidence_id)
    river_union = {name: unary_union(geometries) for name, geometries in normalized_lines.items()}
    selected: dict[str, dict[str, Any]] = {}
    seen_geoids: set[str] = set()
    for index, feature in enumerate(county_features):
        props = feature.get("properties")
        if not isinstance(props, dict):
            raise ValueError(f"county feature[{index}] has no properties object")
        geoid = required_text(props, "GEOID", f"county feature[{index}]")
        state = required_text(props, "STATEFP" if props.get("STATEFP") is not None else "STATE", f"county feature[{index}]")
        name = required_text(props, "NAME", f"county feature[{index}]")
        if len(geoid) != 5 or not geoid.isdigit() or geoid[:2] != state:
            raise ValueError(f"county feature[{index}] has invalid GEOID/STATEFP identity")
        if geoid in seen_geoids:
            raise ValueError(f"duplicate county GEOID: {geoid}")
        seen_geoids.add(geoid)
        if state not in STATES:
            continue
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict):
            raise ValueError(f"county {geoid} has no geometry")
        polygon = shape(geometry)
        if polygon.is_empty or not polygon.is_valid or polygon.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"county {geoid} has invalid polygon geometry")
        intersects = [river for river in RIVER_NAMES if polygon.intersects(river_union[river])]
        if intersects:
            selected[geoid] = {
                "geoid": geoid,
                "state_fips": state,
                "county_name": name,
                "rivers_intersected": intersects,
            }

    if not selected:
        raise ValueError("no IN/IL/KY county polygons intersect the supplied Ohio/Wabash mainstem geometry")

    counties = sorted(selected.values(), key=lambda item: item["geoid"])
    return {
        "schema": "tsm-ohio-wabash-bank-county-scope-v1",
        "status": "CANDIDATE_BANK_COUNTY_SCOPE_ONLY",
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "region": "Tri-State Ohio and Wabash mainstem segments in Indiana, Illinois, and Kentucky",
        "method": "exact polygon intersects with source-identified mainstem linework; no bbox selection and no arbitrary buffer",
        "scope_limitations": [
            "This is a bank-county acquisition index, not a complete floodplain, riparian, or watershed corridor boundary.",
            "A county is selected only when its exact polygon intersects supplied mainstem linework.",
            "Upstream contributing catchments, tributaries, floodplains, parcels, and built assets require their own source-backed coverage products.",
            "No engineering or regulatory use is authorized by this candidate scope receipt."
        ],
        "source_evidence": {
            "river": {**river_manifest, "sha256_verified": True, "file_sha256": sha256_file(rivers_path)},
            "counties": {**county_manifest, "sha256_verified": True, "file_sha256": sha256_file(counties_path)},
            "river_feature_ids": {name: sorted(river_ids[name]) for name in RIVER_NAMES},
            "river_source_class_counts": river_source_classes,
            "river_source_evidence_ids": {name: sorted(set(river_evidence_ids[name])) for name in RIVER_NAMES},
        },
        "county_count": len(counties),
        "counties": counties,
        "publication_eligible": False,
        "engineering_use": False,
        "regulatory_use": False,
    }


def write_atomic(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--river-mainstems", type=Path, required=True)
    parser.add_argument("--river-manifest", type=Path, required=True)
    parser.add_argument("--county-boundaries", type=Path, required=True)
    parser.add_argument("--county-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = derive_scope(args.river_mainstems, args.river_manifest, args.county_boundaries, args.county_manifest)
    write_atomic(args.output, result)
    print(json.dumps({"output": str(args.output), "county_count": result["county_count"],
                      "counties": result["counties"], "status": result["status"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
