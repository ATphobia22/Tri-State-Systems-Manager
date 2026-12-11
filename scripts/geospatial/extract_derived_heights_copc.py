#!/usr/bin/env python3
"""Recover per-building heights from official Indiana 2020 COPC LiDAR tiles.

Class 2 points provide ground samples within a six-foot footprint buffer.
Class 1 points provide roof candidates inside the source footprint and more
than six feet above the building's ground median. A height is DERIVED only
when the point-count, dispersion, and plausibility gates pass.

The source contract is explicit: EPSG:2968, US survey feet, NAVD88 orthometric
heights referenced to GEOID12B. The LAS header must confirm EPSG:2968 and
US-survey-foot horizontal units. If a vertical CRS is embedded in the header,
it must agree with NAVD88 and US-survey-foot units. The source metadata
contract is not a substitute for independent height accuracy validation.

Two-pass processing and content-addressed per-tile checkpoints make the
operation restartable without accepting stale results from a changed input,
tile list, or official source inventory.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

import laspy
import numpy as np
from pyproj import CRS, Transformer
from shapely import points as shapely_points
from shapely.geometry import shape
from shapely.ops import transform as transform_geometry
from shapely.strtree import STRtree

SOURCE_URL_PREFIX = "https://giselevationingov.s3.amazonaws.com/copc/statewide/2020/SPW/ql2/"
TILE_NAME = re.compile(r"^IN2020_[0-9]{8}_12\.copc\.laz$")
CHUNK_SIZE = 50_000
MAX_TILE_BYTES = 8 * 1024 * 1024 * 1024
MAX_RETRIES = 3
GROUND_BUFFER_FT = 6.0
ROOF_MINIMUM_ABOVE_GROUND_FT = 6.0
MIN_GROUND_POINTS = 10
MIN_ROOF_POINTS = 5
MAX_BUILDING_HEIGHT_FT = 328.0
TREE_CLEAN_STDDEV_FT = 10.0
TREE_MAX_STDDEV_FT = 15.0
FTUS_TO_M = 1200.0 / 3937.0
_SPW_TRANSFORMER = Transformer.from_crs("EPSG:4326", "EPSG:2968", always_xy=True)
METHOD = (
    "median(Classification=1 roof candidates >6 ft above per-building "
    "median(Classification=2 ground) - median(Classification=2 ground); "
    "footprint-clipped; robust spread is not survey accuracy"
)


class ExtractionError(RuntimeError):
    """Raised when source, CRS, checkpoint, or output contracts are violated."""


def canonical(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_write_json(path: str | Path, payload: object) -> None:
    atomic_write(Path(path), (json.dumps(payload, indent=2) + "\n").encode("utf-8"))


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    try:
        with temporary.open("wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def atomic_json(path: Path, value: Any) -> None:
    atomic_write(path, canonical(value))


def validate_source_contract(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ExtractionError("Source contract must be an ordinary local file")
    contract = json.loads(path.read_text(encoding="utf-8"))
    required = {
        "schema_version": "tsm.indiana-2020-copc-source-contract.v1",
        "source_url_prefix": SOURCE_URL_PREFIX,
        "horizontal_crs": "EPSG:2968",
        "horizontal_units": "US survey foot",
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID12B",
        "vertical_units": "US survey foot",
        "height_type": "orthometric",
    }
    for key, expected in required.items():
        if contract.get(key) != expected:
            raise ExtractionError(f"Source contract field {key} does not match the approved Indiana 2020 COPC specification")
    sources = contract.get("metadata_sources")
    if not isinstance(sources, list) or not any("69202" in str(item) for item in sources) or not any("rockyweb.usgs.gov" in str(item) for item in sources):
        raise ExtractionError("Source contract must cite the NOAA InPort record and USGS west-area technical report")
    return contract


def validate_tile_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "giselevationingov.s3.amazonaws.com"
        or not parsed.path.startswith("/copc/statewide/2020/SPW/ql2/")
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ExtractionError("COPC tile URL is outside the approved Indiana 2020 West QL2 source")
    name = Path(parsed.path).name
    if not TILE_NAME.fullmatch(name):
        raise ExtractionError("COPC tile filename does not match the approved source naming contract")
    return name


def validate_inventory(inventory_path: Path, geojson: dict[str, Any]) -> tuple[int, str, str, str]:
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    if inventory.get("schema_version") != "tsm.indiana-posey-source-inventory.v1" or inventory.get("source_identity_complete") is not True:
        raise ExtractionError("A complete official IGIO source inventory receipt is mandatory")
    snapshot = inventory.get("snapshot")
    if not isinstance(snapshot, dict) or snapshot.get("identity_complete") is not True:
        raise ExtractionError("Official source inventory must verify the acquired GeoJSON OBJECTID set")
    expected = inventory.get("official_feature_count")
    official_digest = inventory.get("official_sorted_objectids_sha256")
    if type(expected) is not int or expected <= 0 or not isinstance(official_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", official_digest):
        raise ExtractionError("Official source inventory count or OBJECTID digest is invalid")
    features = geojson.get("features")
    if not isinstance(features, list) or len(features) != expected:
        raise ExtractionError("Input GeoJSON cardinality differs from the live official inventory")
    ids: list[int] = []
    for feature in features:
        props = feature.get("properties") if isinstance(feature, dict) else None
        if not isinstance(props, dict):
            raise ExtractionError("Input feature has no properties object")
        value = props.get("igioObjectId", props.get("objectid", props.get("OBJECTID")))
        if type(value) is not int or value < 0:
            raise ExtractionError("Input feature has a missing or invalid official OBJECTID")
        ids.append(value)
    if len(ids) != len(set(ids)):
        raise ExtractionError("Input GeoJSON contains duplicate official OBJECTIDs")
    observed_digest = sha256_bytes(canonical(sorted(ids)))
    if observed_digest != official_digest:
        raise ExtractionError("Input GeoJSON OBJECTID set differs from the live official source inventory")
    stable_identity = {
        "source": inventory.get("source"),
        "source_last_edit_epoch_ms": inventory.get("source_last_edit_epoch_ms"),
        "official_feature_count": expected,
        "official_sorted_objectids_sha256": official_digest,
    }
    if not isinstance(stable_identity["source_last_edit_epoch_ms"], int):
        raise ExtractionError("Official source inventory lacks a stable source edit timestamp")
    return expected, official_digest, sha256_bytes(canonical(stable_identity)), sha256_file(inventory_path)


def parse_tile_list(path: Path) -> list[str]:
    if path.is_symlink() or not path.is_file():
        raise ExtractionError("Tile list must be an ordinary local file")
    urls = []
    seen = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        value = line.strip()
        if not value or value.startswith("#"):
            continue
        name = validate_tile_url(value)
        if name in seen:
            raise ExtractionError(f"Duplicate COPC tile at line {line_number}: {name}")
        seen.add(name)
        urls.append(value)
    return sorted(urls)


def download_tile(url: str, directory: Path) -> tuple[Path, str, int]:
    name = validate_tile_url(url)
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / name
    if destination.exists():
        if destination.is_symlink() or not destination.is_file() or destination.stat().st_size <= 0:
            raise ExtractionError(f"Cached COPC tile is not a regular non-empty file: {name}")
        return destination, sha256_file(destination), destination.stat().st_size
    temporary = destination.with_suffix(destination.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "TSM-COPC-Derived-Height/1.0", "Accept": "application/octet-stream"})
    last_error: Exception | None = None
    for attempt in range(MAX_RETRIES):
        try:
            size = 0
            digest = hashlib.sha256()
            with urllib.request.urlopen(request, timeout=120) as response, temporary.open("wb") as output:
                if response.status != 200:
                    raise ExtractionError("COPC source returned a non-200 response")
                content_length = response.headers.get("Content-Length")
                if content_length and int(content_length) > MAX_TILE_BYTES:
                    raise ExtractionError("COPC tile exceeds the configured size limit")
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    size += len(block)
                    if size > MAX_TILE_BYTES:
                        raise ExtractionError("COPC tile exceeded the configured streaming size limit")
                    digest.update(block)
                    output.write(block)
                output.flush()
                os.fsync(output.fileno())
            if size <= 0:
                raise ExtractionError("COPC source returned an empty tile")
            os.replace(temporary, destination)
            return destination, digest.hexdigest(), size
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, ExtractionError) as exc:
            last_error = exc
            temporary.unlink(missing_ok=True)
            if attempt + 1 < MAX_RETRIES:
                time.sleep(2 ** attempt)
    raise ExtractionError(f"Unable to acquire official COPC tile {name}: {type(last_error).__name__}") from last_error


def inspect_las_header(path: Path, contract: dict[str, Any]) -> dict[str, Any]:
    try:
        with laspy.open(path) as reader:
            header = reader.header
            crs = header.parse_crs()
            if crs is None:
                raise ExtractionError("COPC LAS header has no parseable CRS")
            components = list(crs.sub_crs_list) if crs.is_compound else [crs]
            horizontal = next((component for component in components if component.to_epsg() == 2968), None)
            if horizontal is None:
                raise ExtractionError("COPC tile horizontal CRS is not EPSG:2968")
            units = {axis.unit_name.lower() for axis in horizontal.axis_info}
            if not units or not all("survey foot" in unit for unit in units):
                raise ExtractionError("COPC tile horizontal coordinate units are not US survey feet")
            vertical = next((component for component in components if "NAVD88" in component.name.upper()), None)
            if vertical is not None:
                vertical_units = {axis.unit_name.lower() for axis in vertical.axis_info}
                if not vertical_units or not all("foot" in unit for unit in vertical_units):
                    raise ExtractionError("COPC tile vertical CRS units conflict with the approved source contract")
            if len(header.scales) != 3 or not all(math.isfinite(float(value)) and float(value) > 0 for value in header.scales):
                raise ExtractionError("COPC LAS coordinate scales are invalid")
            dimensions = {str(name).lower() for name in header.point_format.dimension_names}
            if not {"x", "y", "z", "classification"}.issubset(dimensions):
                raise ExtractionError("COPC tile lacks required XYZ or classification dimensions")
            if int(header.point_count) <= 0:
                raise ExtractionError("COPC tile contains no point records")
            return {
                "horizontalCrs": "EPSG:2968",
                "horizontalUnits": contract["horizontal_units"],
                "verticalDatum": contract["vertical_datum"],
                "geoidModel": contract["geoid_model"],
                "verticalUnits": contract["vertical_units"],
                "verticalDatumVerifiedFromSourceMetadata": True,
                "embeddedVerticalCrs": vertical.name if vertical is not None else None,
                "pointCount": int(header.point_count),
                "scales": [float(value) for value in header.scales],
                "bounds": {
                    "min": [float(value) for value in header.mins],
                    "max": [float(value) for value in header.maxs],
                },
            }
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError(f"Unable to inspect COPC tile header: {type(exc).__name__}") from exc


def make_feature_indexes(features: list[dict[str, Any]]) -> tuple[list[int], list[Any], list[Any]]:
    transformer = _SPW_TRANSFORMER
    ids: list[int] = []
    polygons = []
    buffered = []
    for index, feature in enumerate(features):
        props = feature.get("properties") or {}
        if props.get("lidarHeightStatus") == "OK":
            continue
        oid = props.get("igioObjectId", props.get("objectid", props.get("OBJECTID")))
        geometry = feature.get("geometry")
        if type(oid) is not int or oid < 0 or not isinstance(geometry, dict):
            raise ExtractionError(f"Feature {index} cannot be indexed for COPC recovery")
        polygon = shape(geometry)
        if polygon.geom_type not in ("Polygon", "MultiPolygon") or polygon.is_empty or not polygon.is_valid:
            raise ExtractionError(f"Feature OBJECTID={oid} has invalid polygon geometry")
        projected = transform_geometry(transformer.transform, polygon)
        if projected.is_empty or not projected.is_valid or projected.area <= 0:
            raise ExtractionError(f"Feature OBJECTID={oid} failed EPSG:4326 to EPSG:2968 geometry transformation")
        ids.append(oid)
        polygons.append(projected)
        buffered.append(projected.buffer(GROUND_BUFFER_FT))
    return ids, polygons, buffered


def collect_tile_samples(
    tile_path: Path,
    phase: str,
    feature_ids: list[int],
    polygons: list[Any],
    buffered_polygons: list[Any],
    ground_medians: dict[str, float] | None = None,
) -> tuple[dict[str, list[float]], int]:
    tree_geometries = buffered_polygons if phase == "ground" else polygons
    if not tree_geometries:
        return {}, 0
    tree = STRtree(tree_geometries)
    samples: dict[str, list[float]] = defaultdict(list)
    points_read = 0
    try:
        with laspy.open(tile_path) as reader:
            for chunk in reader.chunk_iterator(CHUNK_SIZE):
                x = np.asarray(chunk.x, dtype=np.float64)
                y = np.asarray(chunk.y, dtype=np.float64)
                z = np.asarray(chunk.z, dtype=np.float64)
                classification = np.asarray(chunk.classification, dtype=np.uint8)
                points_read += len(z)
                class_code = 2 if phase == "ground" else 1
                mask = (classification == class_code) & np.isfinite(x) & np.isfinite(y) & np.isfinite(z)
                if phase == "roof" and ground_medians is None:
                    raise ExtractionError("Roof pass requires completed ground medians")
                selected = np.flatnonzero(mask)
                if selected.size == 0:
                    continue
                query_points = shapely_points(x[selected], y[selected])
                pairs = np.asarray(tree.query(query_points, predicate="intersects"))
                if pairs.size == 0:
                    continue
                point_indexes, geometry_indexes = pairs[0], pairs[1]
                # A return intersecting multiple footprints is ambiguous and
                # cannot be used to assign height evidence to either building.
                match_counts = np.bincount(point_indexes, minlength=len(selected))
                unique_matches = match_counts[point_indexes] == 1
                point_indexes = point_indexes[unique_matches]
                geometry_indexes = geometry_indexes[unique_matches]
                if point_indexes.size == 0:
                    continue
                matched_z = z[selected[point_indexes]]
                if phase == "roof":
                    thresholds = np.fromiter(
                        (ground_medians.get(str(feature_ids[index]), math.inf) + ROOF_MINIMUM_ABOVE_GROUND_FT
                         for index in geometry_indexes),
                        dtype=np.float64,
                        count=len(geometry_indexes),
                    )
                    keep = matched_z > thresholds
                    matched_z = matched_z[keep]
                    geometry_indexes = geometry_indexes[keep]
                if matched_z.size == 0:
                    continue
                order = np.argsort(geometry_indexes, kind="stable")
                sorted_indexes = geometry_indexes[order]
                sorted_z = matched_z[order]
                unique_indexes, starts = np.unique(sorted_indexes, return_index=True)
                ends = np.append(starts[1:], len(sorted_indexes))
                for geometry_index, start, end in zip(unique_indexes.tolist(), starts.tolist(), ends.tolist()):
                    oid = str(feature_ids[geometry_index])
                    samples[oid].extend(float(value) for value in sorted_z[start:end])
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError(f"COPC point extraction failed during {phase} pass: {type(exc).__name__}") from exc
    return dict(samples), points_read


def write_checkpoint_result(
    checkpoint_dir: Path,
    state: dict[str, Any],
    phase: str,
    tile_key: str,
    tile_sha256: str,
    samples: dict[str, list[float]],
) -> None:
    relative = Path("results") / phase / f"{tile_key}.json.gz"
    destination = checkpoint_dir / relative
    if destination.exists() or destination.is_symlink():
        raise ExtractionError("Refusing to overwrite an existing COPC checkpoint result")
    payload = {
        "schemaVersion": 1,
        "phase": phase,
        "tileKey": tile_key,
        "sourceTileSha256": tile_sha256,
        "samples": {key: values for key, values in sorted(samples.items())},
    }
    compressed = gzip.compress(canonical(payload), mtime=0)
    atomic_write(destination, compressed)
    state["completed_tiles"][f"{phase}:{tile_key}"] = {
        "result_file": relative.as_posix(),
        "sha256": sha256_bytes(compressed),
        "source_tile_sha256": tile_sha256,
    }
    atomic_json(checkpoint_dir / "state.json", state)


def load_checkpoint_result(checkpoint_dir: Path, entry: dict[str, Any], expected_phase: str) -> dict[str, list[float]]:
    relative = Path(str(entry.get("result_file", "")))
    if relative.is_absolute() or ".." in relative.parts:
        raise ExtractionError("Checkpoint result path escapes its root")
    path = checkpoint_dir / relative
    if not path.resolve().is_relative_to(checkpoint_dir.resolve()):
        raise ExtractionError("Checkpoint result resolves outside its root")
    if path.is_symlink() or not path.is_file() or sha256_file(path) != entry.get("sha256"):
        raise ExtractionError("Checkpoint result is missing or has a SHA-256 mismatch")
    payload = json.loads(gzip.decompress(path.read_bytes()))
    if payload.get("schemaVersion") != 1 or payload.get("phase") != expected_phase:
        raise ExtractionError("Checkpoint result schema or phase mismatch")
    samples = payload.get("samples")
    if not isinstance(samples, dict):
        raise ExtractionError("Checkpoint sample payload is malformed")
    output: dict[str, list[float]] = {}
    for key, values in samples.items():
        if not isinstance(values, list) or any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in values):
            raise ExtractionError("Checkpoint contains invalid sample values")
        output[str(key)] = [float(value) for value in values]
    return output


def initialize_checkpoint(
    checkpoint_dir: Path,
    input_sha256: str,
    tile_list_sha256: str,
    inventory_identity_sha256: str,
    inventory_file_sha256: str,
    official_id_sha256: str,
    source_contract_sha256: str,
) -> dict[str, Any]:
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    state_path = checkpoint_dir / "state.json"
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        expected = {
            "schema_version": 1,
            "input_geojson_sha256": input_sha256,
            "tile_list_sha256": tile_list_sha256,
            "source_inventory_identity_sha256": inventory_identity_sha256,
            "official_sorted_objectids_sha256": official_id_sha256,
            "source_contract_sha256": source_contract_sha256,
        }
        for key, value in expected.items():
            if state.get(key) != value:
                raise ExtractionError(f"Checkpoint cannot resume because {key} changed")
        completed = state.get("completed_tiles")
        if not isinstance(completed, dict):
            raise ExtractionError("Checkpoint completed_tiles must be an object")
        if not isinstance(state.get("tile_metadata", {}), dict):
            raise ExtractionError("Checkpoint tile_metadata must be an object")
        receipt_hashes = state.get("source_inventory_receipt_file_sha256s")
        if not isinstance(receipt_hashes, list):
            receipt_hashes = [state.get("source_inventory_file_sha256")]
        if inventory_file_sha256 not in receipt_hashes:
            receipt_hashes.append(inventory_file_sha256)
            state["source_inventory_receipt_file_sha256s"] = receipt_hashes
            atomic_json(state_path, state)
        for entry in completed.values():
            load_checkpoint_result(checkpoint_dir, entry, Path(entry["result_file"]).parts[1])
        return state
    results = checkpoint_dir / "results"
    if results.exists() and any(results.rglob("*")):
        raise ExtractionError("Unsealed checkpoint result files exist without state.json")
    state = {
        "schema_version": 1,
        "input_geojson_sha256": input_sha256,
        "tile_list_sha256": tile_list_sha256,
        "source_inventory_identity_sha256": inventory_identity_sha256,
        "source_inventory_file_sha256": inventory_file_sha256,
        "source_inventory_receipt_file_sha256s": [inventory_file_sha256],
        "official_sorted_objectids_sha256": official_id_sha256,
        "source_contract_sha256": source_contract_sha256,
        "completed_tiles": {},
        "tile_metadata": {},
    }
    atomic_json(state_path, state)
    return state


def aggregate_phase(checkpoint_dir: Path, state: dict[str, Any], phase: str) -> dict[str, list[float]]:
    combined: dict[str, list[float]] = defaultdict(list)
    for key, entry in sorted(state["completed_tiles"].items()):
        if not key.startswith(phase + ":"):
            continue
        samples = load_checkpoint_result(checkpoint_dir, entry, phase)
        for oid, values in samples.items():
            combined[oid].extend(values)
    return dict(combined)


def robust_mad(values: list[float]) -> float:
    center = statistics.median(values)
    return statistics.median([abs(value - center) for value in values])


def derive_height_record(
    ground_values: list[float],
    roof_values: list[float],
    source_tile_count: int,
    vertical_datum_verified: bool,
) -> dict[str, Any]:
    if len(ground_values) < MIN_GROUND_POINTS:
        return {"lidarHeightStatus": "UNAVAILABLE", "heightProvenance": "UNAVAILABLE", "heightUnavailableReason": "insufficient-ground-points"}
    if len(roof_values) < MIN_ROOF_POINTS:
        return {"lidarHeightStatus": "UNAVAILABLE", "heightProvenance": "UNAVAILABLE", "heightUnavailableReason": "insufficient-roof-points"}
    ground_ft = float(statistics.median(ground_values))
    roof_ft = float(statistics.median(roof_values))
    height_ft = roof_ft - ground_ft
    roof_stddev_ft = float(np.std(np.asarray(roof_values, dtype=np.float64)))
    if not all(math.isfinite(value) for value in (ground_ft, roof_ft, height_ft, roof_stddev_ft)):
        return {"lidarHeightStatus": "UNAVAILABLE", "heightProvenance": "UNAVAILABLE", "heightUnavailableReason": "non-finite-height-statistic"}
    if height_ft <= 0 or height_ft > MAX_BUILDING_HEIGHT_FT:
        return {"lidarHeightStatus": "UNAVAILABLE", "heightProvenance": "UNAVAILABLE", "heightUnavailableReason": "implausible-height"}
    if roof_stddev_ft > TREE_MAX_STDDEV_FT:
        return {"lidarHeightStatus": "UNAVAILABLE", "heightProvenance": "UNAVAILABLE", "heightUnavailableReason": "tree-confound-unreliable"}
    quality = "DERIVED_CLEAN" if roof_stddev_ft <= TREE_CLEAN_STDDEV_FT else "DERIVED_TREE_MARGIN"
    ground_mad = robust_mad(ground_values)
    roof_mad = robust_mad(roof_values)
    uncertainty_m = 1.4826 * (ground_mad + roof_mad) * FTUS_TO_M
    confidence = (
        "HIGH" if len(roof_values) >= 30 and len(ground_values) >= 15 and uncertainty_m <= 0.30
        else "MEDIUM" if len(roof_values) >= 10 and len(ground_values) >= 5 and uncertainty_m <= 0.75
        else "LOW"
    )
    datum = "NAVD88" if vertical_datum_verified else "UNVERIFIED"
    return {
        "lidarHeightStatus": "OK",
        "heightProvenance": "DERIVED",
        "lidarHeightM": round(height_ft * FTUS_TO_M, 4),
        "lidarHeightFt": round(height_ft, 3),
        "lidarGroundElevM": round(ground_ft * FTUS_TO_M, 4),
        "lidarRoofElevM": round(roof_ft * FTUS_TO_M, 4),
        "lidarHeightDatum": datum,
        "lidarHeightDatumVerified": vertical_datum_verified,
        "lidarHeightUnit": "ftUS",
        "lidarHeightUncertaintyM": round(uncertainty_m, 4),
        "lidarHeightConfidence": confidence,
        "lidarHeightQuality": quality,
        "heightQuality": quality,
        "lidarHeightMethod": METHOD,
        "lidarSource": "Indiana 2020 statewide West QL2 COPC; Class 1 roof and Class 2 ground returns",
        "lidarRoofPoints": len(roof_values),
        "lidarGroundPoints": len(ground_values),
        "canopyOcclusionStatus": "POSSIBLE_CANOPY_OCCLUSION",
        "canopyPointsWithinFootprint": None,
        "lidarSourceTileCount": source_tile_count,
        "heightAcceptanceStatus": "PROVISIONAL_REQUIRES_ACCEPTANCE_CHAIN" if vertical_datum_verified else "BLOCKED_VERTICAL_DATUM",
        "heightIsSurveyAccuracy": False,
    }


def run(args: argparse.Namespace) -> dict[str, Any]:
    for output in (args.output, args.tile_manifest):
        if output.exists() or output.is_symlink():
            raise ExtractionError("Refusing to overwrite existing output or evidence")
    geojson_path = args.geojson
    if geojson_path.is_symlink() or not geojson_path.is_file():
        raise ExtractionError("Input GeoJSON must be an ordinary local file")
    geojson = json.loads(geojson_path.read_text(encoding="utf-8"))
    if geojson.get("type") != "FeatureCollection" or not isinstance(geojson.get("features"), list):
        raise ExtractionError("Input must be a GeoJSON FeatureCollection")
    contract = validate_source_contract(args.source_contract)
    expected, official_id_sha256, inventory_identity_sha256, inventory_file_sha256 = validate_inventory(args.source_inventory, geojson)
    source_contract_sha256 = sha256_file(args.source_contract)
    urls = parse_tile_list(args.tile_list)
    input_sha256 = sha256_file(geojson_path)
    tile_list_sha256 = sha256_file(args.tile_list)
    gap_features = [
        feature for feature in geojson["features"]
        if (feature.get("properties") or {}).get("lidarHeightStatus") != "OK"
    ]
    if gap_features and not urls:
        raise ExtractionError("Height gaps exist but the official COPC tile list is empty")
    if not gap_features and urls:
        raise ExtractionError("COPC tile list is non-empty even though no height gaps remain")
    feature_ids, polygons, buffered = make_feature_indexes(geojson["features"])
    state = initialize_checkpoint(
        args.checkpoint_dir, input_sha256, tile_list_sha256,
        inventory_identity_sha256, inventory_file_sha256,
        official_id_sha256, source_contract_sha256,
    )
    tile_records: dict[str, dict[str, Any]] = {}
    for url in urls:
        name = validate_tile_url(url)
        tile_key = sha256_bytes(url.encode("utf-8"))[:20]
        existing_ground = state["completed_tiles"].get(f"ground:{tile_key}")
        existing_roof = state["completed_tiles"].get(f"roof:{tile_key}")
        tile_path = args.tile_dir / name
        if existing_ground and existing_roof:
            metadata = state.get("tile_metadata", {}).get(tile_key)
            if not isinstance(metadata, dict):
                raise ExtractionError(f"Resumed COPC checkpoint lacks sealed tile metadata: {name}")
            tile_records[name] = {**metadata, "checkpointResumed": True}
            continue
        tile_path, tile_sha256, tile_bytes = download_tile(url, args.tile_dir)
        header = inspect_las_header(tile_path, contract)
        tile_metadata = {
            "url": url,
            "name": name,
            "sha256": tile_sha256,
            "bytes": tile_bytes,
            **header,
        }
        state.setdefault("tile_metadata", {})[tile_key] = tile_metadata
        atomic_json(args.checkpoint_dir / "state.json", state)
        tile_records[name] = {**tile_metadata, "checkpointResumed": False}
        if not existing_ground:
            samples, points_read = collect_tile_samples(tile_path, "ground", feature_ids, polygons, buffered)
            write_checkpoint_result(args.checkpoint_dir, state, "ground", tile_key, tile_sha256, samples)
            tile_records[name]["groundPointsRead"] = points_read
        elif existing_ground["source_tile_sha256"] != tile_sha256:
            raise ExtractionError(f"Source tile SHA-256 changed during checkpoint resume: {name}")
    ground_samples = aggregate_phase(args.checkpoint_dir, state, "ground")
    ground_medians = {
        oid: float(statistics.median(values))
        for oid, values in ground_samples.items()
        if len(values) >= MIN_GROUND_POINTS
    }
    for url in urls:
        name = validate_tile_url(url)
        tile_key = sha256_bytes(url.encode("utf-8"))[:20]
        existing_roof = state["completed_tiles"].get(f"roof:{tile_key}")
        if existing_roof:
            continue
        tile_path = args.tile_dir / name
        if not tile_path.is_file():
            tile_path, tile_sha256, _ = download_tile(url, args.tile_dir)
        else:
            tile_sha256 = sha256_file(tile_path)
        ground_entry = state["completed_tiles"].get(f"ground:{tile_key}")
        if not ground_entry or ground_entry["source_tile_sha256"] != tile_sha256:
            raise ExtractionError(f"Ground checkpoint and current COPC tile disagree: {name}")
        samples, points_read = collect_tile_samples(
            tile_path, "roof", feature_ids, polygons, buffered, ground_medians
        )
        write_checkpoint_result(args.checkpoint_dir, state, "roof", tile_key, tile_sha256, samples)
        tile_records[name]["roofPointsRead"] = points_read
    roof_samples = aggregate_phase(args.checkpoint_dir, state, "roof")
    vertical_verified = (
        contract["vertical_datum"] == "NAVD88"
        and contract["geoid_model"] == "GEOID12B"
        and contract["vertical_units"] == "US survey foot"
        and contract["height_type"] == "orthometric"
    )
    manifest = {
        "schemaVersion": "tsm.indiana-2020-copc-tile-manifest.v1",
        "sourceContractSha256": sha256_file(args.source_contract),
        "sourceInventoryIdentitySha256": inventory_identity_sha256,
        "sourceInventoryFileSha256": inventory_file_sha256,
        "sourceContractSha256": source_contract_sha256,
        "officialSortedObjectIdsSha256": official_id_sha256,
        "inputGeojsonSha256": input_sha256,
        "tileListSha256": tile_list_sha256,
        "officialFeatureCount": expected,
        "gapFeatureCount": len(gap_features),
        "horizontalCrs": "EPSG:2968",
        "verticalDatum": contract["vertical_datum"],
        "geoidModel": contract["geoid_model"],
        "verticalDatumVerifiedFromOfficialSourceMetadata": vertical_verified,
        "tiles": [tile_records[key] for key in sorted(tile_records)],
        "checkpointCompletedTilePhases": len(state["completed_tiles"]),
        "heightMethod": METHOD,
        "engineeringAcceptance": False,
        "surveyAccuracyClaim": False,
    }
    manifest_bytes = canonical(manifest)
    atomic_write(args.tile_manifest, manifest_bytes)
    manifest_sha256 = sha256_bytes(manifest_bytes)
    for feature in geojson["features"]:
        props = feature.get("properties") or {}
        if props.get("lidarHeightStatus") == "OK":
            continue
        oid = str(props.get("igioObjectId", props.get("objectid", props.get("OBJECTID"))))
        record = derive_height_record(
            ground_samples.get(oid, []),
            roof_samples.get(oid, []),
            len(urls),
            vertical_verified,
        )
        props.update(record)
        props["lidarSourceManifest"] = args.tile_manifest.name
        props["lidarSourceManifestSha256"] = manifest_sha256
        props["lidarSourceGeoidModel"] = contract["geoid_model"]
        props["lidarSourceHorizontalCrs"] = contract["horizontal_crs"]
        props["lidarSourceVerticalDatumVerified"] = vertical_verified
        props["authorityClass"] = "DERIVED"
    output_bytes = canonical(geojson)
    atomic_write(args.output, output_bytes)
    output_sha = sha256_bytes(output_bytes)
    atomic_write(args.output.with_suffix(args.output.suffix + ".sha256"), f"{output_sha}  {args.output.name}\n".encode("ascii"))
    summary = {
        "schemaVersion": "tsm.indiana-copc-extraction-summary.v1",
        "officialFeatureCount": expected,
        "gapFeatureCount": len(gap_features),
        "derivedHeightCount": sum(1 for feature in geojson["features"] if (feature.get("properties") or {}).get("heightProvenance") == "DERIVED" and (feature.get("properties") or {}).get("lidarHeightStatus") == "OK"),
        "heightUnavailableCount": sum(1 for feature in geojson["features"] if (feature.get("properties") or {}).get("lidarHeightStatus") != "OK"),
        "tileCount": len(urls),
        "verticalDatumVerified": vertical_verified,
        "tileManifestSha256": manifest_sha256,
        "outputSha256": output_sha,
        "checkpointCompletedTilePhases": len(state["completed_tiles"]),
        "engineeringAcceptance": False,
    }
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geojson", required=True, type=Path)
    parser.add_argument("--tile-list", required=True, type=Path)
    parser.add_argument("--tile-dir", required=True, type=Path)
    parser.add_argument("--out", dest="output", required=True, type=Path)
    parser.add_argument("--tile-manifest", required=True, type=Path)
    parser.add_argument("--checkpoint-dir", required=True, type=Path)
    parser.add_argument("--source-contract", required=True, type=Path)
    parser.add_argument("--source-inventory", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = run(args)
    except (OSError, ValueError, KeyError, TypeError, ExtractionError) as exc:
        print(f"COPC extraction rejected: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


def load_tile_arrays(tile_path: str | Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Backward-compatible single-tile loader; production recovery uses chunked streaming."""
    points = laspy.read(str(tile_path))
    return (
        np.asarray(points.x, dtype=np.float64),
        np.asarray(points.y, dtype=np.float64),
        np.asarray(points.z, dtype=np.float64),
        np.asarray(points.classification, dtype=np.uint8),
    )


def lonlat_to_spw(longitude: float, latitude: float) -> tuple[float, float]:
    """Transform WGS84 longitude/latitude to EPSG:2968 US survey feet."""
    if (
        isinstance(longitude, bool) or isinstance(latitude, bool)
        or not math.isfinite(float(longitude)) or not math.isfinite(float(latitude))
        or not -180.0 <= float(longitude) <= 180.0
        or not -90.0 <= float(latitude) <= 90.0
    ):
        raise ValueError("Invalid WGS84 footprint coordinate")
    x, y = _SPW_TRANSFORMER.transform(float(longitude), float(latitude))
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("WGS84 to EPSG:2968 transformation returned a non-finite coordinate")
    return float(x), float(y)


def get_footprint_polygons_spw(geometry: dict[str, Any]) -> list[list[list[tuple[float, float]]]]:
    """Transform every Polygon/MultiPolygon ring while preserving courtyard holes."""
    if not isinstance(geometry, dict):
        raise ValueError("Footprint geometry must be an object")
    kind = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if kind == "Polygon":
        raw_parts = [coordinates]
    elif kind == "MultiPolygon":
        raw_parts = coordinates
    else:
        raise ValueError("Footprint must be Polygon or MultiPolygon")
    if not isinstance(raw_parts, list) or not raw_parts:
        raise ValueError("Footprint has no polygon parts")
    parts: list[list[list[tuple[float, float]]]] = []
    for raw_rings in raw_parts:
        if not isinstance(raw_rings, list) or not raw_rings:
            raise ValueError("Polygon has no rings")
        rings = []
        for raw_ring in raw_rings:
            if not isinstance(raw_ring, list) or len(raw_ring) < 4:
                raise ValueError("Footprint ring must contain at least four coordinates")
            ring = []
            for coordinate in raw_ring:
                if not isinstance(coordinate, (list, tuple)) or len(coordinate) < 2:
                    raise ValueError("Footprint coordinate must contain longitude and latitude")
                ring.append(lonlat_to_spw(coordinate[0], coordinate[1]))
            if ring[0] != ring[-1]:
                raise ValueError("Footprint ring is not closed")
            rings.append(ring)
        parts.append(rings)
    return parts


def get_footprint_ring_spw(geometry: dict[str, Any]) -> list[tuple[float, float]]:
    """Return the first exterior ring for legacy single-ring callers."""
    return get_footprint_polygons_spw(geometry)[0][0]


def _normalize_footprint_parts(footprint: Any) -> list[list[list[tuple[float, float]]]]:
    def is_ring(value: Any) -> bool:
        return (
            isinstance(value, (list, tuple)) and len(value) >= 4
            and isinstance(value[0], (list, tuple)) and len(value[0]) >= 2
            and all(isinstance(number, (int, float)) and not isinstance(number, bool) for number in value[0][:2])
        )
    if is_ring(footprint):
        return [[list(footprint)]]
    if not isinstance(footprint, (list, tuple)) or not footprint:
        raise ValueError("Footprint polygon collection is empty")
    if is_ring(footprint[0]):
        return [[list(footprint)]]
    parts = []
    for part in footprint:
        if not isinstance(part, (list, tuple)) or not part or not all(is_ring(ring) for ring in part):
            raise ValueError("Footprint polygon part or ring is malformed")
        parts.append([list(ring) for ring in part])
    return parts


def point_in_footprint(x: float, y: float, polygons: Any) -> bool:
    """Test all polygon parts and holes; points in courtyards are excluded."""
    from shapely.geometry import Point, Polygon

    if not math.isfinite(float(x)) or not math.isfinite(float(y)):
        return False
    for rings in _normalize_footprint_parts(polygons):
        polygon = Polygon(rings[0], holes=rings[1:])
        if polygon.is_valid and polygon.covers(Point(float(x), float(y))):
            return True
    return False


def extract_derived_height(
    tile_path: str | Path,
    footprint: Any,
    arrays: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray] | None = None,
) -> dict[str, Any]:
    """Compatibility helper for one building; production workflow uses two-pass tile streaming."""
    try:
        x, y, z, classification = arrays if arrays is not None else load_tile_arrays(tile_path)
    except Exception as exc:
        return {
            "lidarHeightStatus": f"error:tile-read-failed:{exc}",
            "heightProvenance": "UNAVAILABLE",
            "heightUnavailableReason": "tile-read-failed",
        }
    if not (len(x) == len(y) == len(z) == len(classification)):
        raise ValueError("COPC point arrays have inconsistent lengths")
    ground = [
        float(z[index]) for index in range(len(z))
        if int(classification[index]) == 2
        and all(math.isfinite(float(value)) for value in (x[index], y[index], z[index]))
        and point_in_footprint(float(x[index]), float(y[index]), footprint)
    ]
    if len(ground) < MIN_GROUND_POINTS:
        return {
            "lidarHeightStatus": f"insufficient-ground-points:{len(ground)}",
            "heightProvenance": "UNAVAILABLE",
            "heightUnavailableReason": "insufficient-ground-points",
        }
    ground_median = float(statistics.median(ground))
    roof = [
        float(z[index]) for index in range(len(z))
        if int(classification[index]) == 1
        and all(math.isfinite(float(value)) for value in (x[index], y[index], z[index]))
        and float(z[index]) > ground_median + ROOF_MINIMUM_ABOVE_GROUND_FT
        and point_in_footprint(float(x[index]), float(y[index]), footprint)
    ]
    if len(roof) < MIN_ROOF_POINTS:
        return {
            "lidarHeightStatus": f"insufficient-roof-points:{len(roof)}",
            "heightProvenance": "UNAVAILABLE",
            "heightUnavailableReason": "insufficient-roof-points",
        }
    record = derive_height_record(ground, roof, 1, False)
    if record["lidarHeightStatus"] != "OK":
        reason = record.get("heightUnavailableReason", "height-unavailable")
        return {
            **record,
            "lidarHeightStatus": f"{reason}:{float(np.std(np.asarray(roof, dtype=np.float64))):.3f}",
        }
    record["heightQuality"] = record["lidarHeightQuality"]
    return record
