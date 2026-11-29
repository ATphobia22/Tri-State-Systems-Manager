#!/usr/bin/env python3
"""Create and seal a bounded, source-linked Posey visualization sample.

This path is deliberately separate from countywide scientific acceptance. It
selects only per-building OBSERVED/DERIVED LiDAR heights and NAVD88 ground
evidence, never fills gaps, and seals the resulting LOD1 preview as
non-engineering and non-publishable. Synthetic records belong only in tests.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any

PRODUCT_CLASS = "NON_ENGINEERING_VISUALIZATION_SAMPLE"
ALLOWED_HEIGHT_SOURCES = {"OBSERVED", "DERIVED"}
OBSERVED_SOURCE_PREFIX = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/"
DERIVED_SOURCE_PREFIX = "https://giselevationingov.s3.amazonaws.com/copc/statewide/2020/SPW/ql2/"


def canonical_id_sha256(ids: list[int]) -> str:
    payload = json.dumps(sorted(ids), separators=(",", ":"), sort_keys=True) + "\n"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def finite_number(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def source_object_id(feature: dict[str, Any]) -> int:
    value = (feature.get("properties") or {}).get("igioObjectId")
    if type(value) is not int or value < 0:
        raise ValueError("every source feature must have a non-negative integer igioObjectId")
    return value


def exclusion_reason(feature: dict[str, Any]) -> str | None:
    properties = feature.get("properties") or {}
    if properties.get("lidarHeightStatus") != "OK":
        return "height-not-available"
    provenance = properties.get("heightProvenance")
    if provenance not in ALLOWED_HEIGHT_SOURCES:
        return "height-provenance-not-observed-or-derived"
    height = properties.get("lidarHeightFt")
    if not finite_number(height) or not 0 < height <= 328:
        return "height-not-finite-or-out-of-range"
    spread = properties.get("lidarHeightUncertaintyM")
    if not finite_number(spread) or spread < 0:
        return "height-robust-spread-indicator-unavailable"
    if properties.get("lidarHeightConfidence") not in ("HIGH", "MEDIUM", "LOW"):
        return "height-confidence-unavailable"
    if properties.get("lidarHeightDatum") != "NAVD88" or properties.get("lidarHeightUnit") != "ftUS":
        return "height-datum-or-unit-unverified"
    source_uri = properties.get("lidarSource")
    method = properties.get("heightProvenanceMethod")
    if not isinstance(source_uri, str) or not isinstance(method, str) or not method.strip():
        return "height-source-uri-or-method-unavailable"
    if provenance == "OBSERVED":
        if not source_uri.startswith(OBSERVED_SOURCE_PREFIX) or method != "3DEP EPT Class 6 building points":
            return "observed-source-or-method-not-authoritative"
    elif provenance == "DERIVED":
        if (not source_uri.startswith(DERIVED_SOURCE_PREFIX)
                or method != "Indiana 2020 COPC elevated Class 1 returns (footprint-clipped)"):
            return "derived-source-or-method-not-authoritative"
    ground_lidar = finite_number(properties.get("lidarGroundElevM"))
    ground_dem = any(
        finite_number(properties.get(key))
        for key in ("groundElevationMeanFt", "groundElevationFt", "groundElevationMinFt", "groundElevationMaxFt")
    )
    if ground_lidar:
        if properties.get("lidarHeightDatum") != "NAVD88" or properties.get("lidarHeightUnit") != "ftUS":
            return "lidar-ground-datum-or-unit-unverified"
    elif ground_dem:
        if properties.get("groundElevationDatum") != "NAVD88" or properties.get("groundElevationUnit") != "ftUS":
            return "dem-ground-datum-or-unit-unverified"
    else:
        return "ground-elevation-unavailable"
    geometry = feature.get("geometry")
    if not isinstance(geometry, dict) or geometry.get("type") not in ("Polygon", "MultiPolygon"):
        return "footprint-geometry-unavailable"
    if not isinstance(geometry.get("coordinates"), list) or not geometry["coordinates"]:
        return "footprint-coordinates-unavailable"
    return None


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def prepare_sample(
    input_path: Path,
    inventory_path: Path,
    output_path: Path,
    receipt_path: Path,
    expected_inventory_count: int,
    sample_size: int,
) -> dict[str, Any]:
    if type(expected_inventory_count) is not int or expected_inventory_count < 1:
        raise ValueError("expected inventory count must be a positive integer")
    if type(sample_size) is not int or sample_size < 1 or sample_size > 500:
        raise ValueError("sample size must be between 1 and 500")
    if output_path.exists() or receipt_path.exists():
        raise FileExistsError("refusing to overwrite an existing visualization sample or receipt")

    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    if inventory.get("source_identity_complete") is not True:
        raise ValueError("official source inventory identity is incomplete")
    if inventory.get("official_feature_count") != expected_inventory_count:
        raise ValueError("official inventory count does not match the live expected count")
    official_digest = inventory.get("official_sorted_objectids_sha256")
    if not isinstance(official_digest, str) or len(official_digest) != 64:
        raise ValueError("official sorted OBJECTID digest is missing")

    data = json.loads(input_path.read_text(encoding="utf-8"))
    features = data.get("features")
    if not isinstance(features, list) or len(features) != expected_inventory_count:
        raise ValueError("merged source feature count does not match the live official inventory")
    ids = [source_object_id(feature) for feature in features]
    if len(ids) != len(set(ids)):
        raise ValueError("merged source contains duplicate OBJECTIDs")
    actual_digest = canonical_id_sha256(ids)
    if actual_digest != official_digest:
        raise ValueError("merged source OBJECTID digest does not match the official inventory receipt")

    ordered = sorted(features, key=source_object_id)
    selected: list[dict[str, Any]] = []
    excluded: dict[str, int] = {}
    eligible_counts = {"OBSERVED": 0, "DERIVED": 0}
    for feature in ordered:
        reason = exclusion_reason(feature)
        if reason is not None:
            excluded[reason] = excluded.get(reason, 0) + 1
            continue
        provenance = feature["properties"]["heightProvenance"]
        eligible_counts[provenance] += 1
        if len(selected) < sample_size:
            selected.append(feature)
    if len(selected) != sample_size:
        raise ValueError(
            f"only {len(selected)} source-linked features qualify; {sample_size} required; "
            "no estimated or default heights will be substituted"
        )

    selected_ids = [source_object_id(feature) for feature in selected]
    selected_counts = {
        "OBSERVED": sum(feature["properties"]["heightProvenance"] == "OBSERVED" for feature in selected),
        "DERIVED": sum(feature["properties"]["heightProvenance"] == "DERIVED" for feature in selected),
    }
    height_evidence = [
        {
            "objectId": source_object_id(feature),
            "heightProvenance": feature["properties"]["heightProvenance"],
            "heightRobustSpreadIndicatorM": round(float(feature["properties"]["lidarHeightUncertaintyM"]), 3),
            "heightConfidence": feature["properties"]["lidarHeightConfidence"],
        }
        for feature in selected
    ]
    spreads = [item["heightRobustSpreadIndicatorM"] for item in height_evidence]
    spread_summary = {
        "min": min(spreads),
        "max": max(spreads),
        "mean": round(sum(spreads) / len(spreads), 6),
        "interpretation": "robust point-cloud spread indicator; not survey accuracy or a confidence interval",
    }
    confidence_counts = {
        level: sum(item["heightConfidence"] == level for item in height_evidence)
        for level in ("HIGH", "MEDIUM", "LOW")
    }
    receipt = {
        "schemaVersion": "tsm.posey.visualization-sample.v1",
        "productClass": PRODUCT_CLASS,
        "sourceInventory": {
            "featureCount": expected_inventory_count,
            "officialSortedObjectIdsSha256": official_digest,
            "receiptSha256": sha256_file(inventory_path),
        },
        "sourceData": {
            "mergedGeoJsonSha256": sha256_file(input_path),
            "featureCount": len(features),
        },
        "sample": {
            "featureCount": len(selected),
            "selectedObjectIds": selected_ids,
            "selectedObjectIdsSha256": canonical_id_sha256(selected_ids),
            "heightEvidenceCounts": selected_counts,
            "heightEvidenceByObjectId": height_evidence,
            "heightRobustSpreadIndicatorSummaryM": spread_summary,
            "heightConfidenceCounts": confidence_counts,
        },
        "eligibleSourceLinkedCount": sum(eligible_counts.values()),
        "eligibleHeightEvidenceCounts": eligible_counts,
        "excludedFeatureCounts": dict(sorted(excluded.items())),
        "publicationEligible": False,
        "scientificAcceptanceEligible": False,
        "engineeringUse": False,
        "regulatoryUse": False,
        "humanReviewStatus": "NOT_REVIEWED",
        "sampleEstimatedHeightCount": 0,
        "sampleDefaultOrOvertureHeightCount": 0,
    }
    write_json(receipt_path, receipt)
    sample_data = dict(data)
    sample_data["features"] = selected
    sample_data["tsmPreview"] = {
        "productClass": PRODUCT_CLASS,
        "receiptSha256": sha256_file(receipt_path),
        "publicationEligible": False,
        "engineeringUse": False,
        "regulatoryUse": False,
    }
    write_json(output_path, sample_data)
    return receipt


def _tile_source_ids(node: dict[str, Any]) -> list[int]:
    ids: list[int] = []
    metadata = (node.get("extras") or {}).get("tsm") or {}
    sid = metadata.get("sourceObjectId")
    if sid is not None:
        if type(sid) is not int or sid < 0:
            raise ValueError("tileset contains an invalid sourceObjectId")
        ids.append(sid)
    for child in node.get("children", []):
        ids.extend(_tile_source_ids(child))
    return ids


def seal_visualization_tiles(tiles_dir: Path, receipt_path: Path) -> dict[str, Any]:
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("productClass") != PRODUCT_CLASS:
        raise ValueError("receipt is not a TSM non-engineering visualization sample")
    if any(receipt.get(key) is not False for key in (
        "publicationEligible", "scientificAcceptanceEligible", "engineeringUse", "regulatoryUse"
    )) or receipt.get("humanReviewStatus") != "NOT_REVIEWED":
        raise ValueError("receipt authority and human-review flags are not fail-closed")
    source_inventory = receipt.get("sourceInventory", {})
    source_data = receipt.get("sourceData", {})
    if (not isinstance(source_inventory.get("featureCount"), int)
            or source_inventory["featureCount"] < 1
            or source_data.get("featureCount") != source_inventory["featureCount"]):
        raise ValueError("receipt full-inventory counts are inconsistent")
    for digest in (
        source_inventory.get("receiptSha256"),
        source_inventory.get("officialSortedObjectIdsSha256"),
        source_data.get("mergedGeoJsonSha256"),
    ):
        if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest.lower()):
            raise ValueError("receipt source digest is missing or malformed")
    expected_ids = receipt.get("sample", {}).get("selectedObjectIds")
    if not isinstance(expected_ids, list) or not expected_ids:
        raise ValueError("receipt has no selected source identities")
    expected_ids = sorted(expected_ids)
    sample_count = len(expected_ids)
    if canonical_id_sha256(expected_ids) != receipt["sample"].get("selectedObjectIdsSha256"):
        raise ValueError("receipt selected OBJECTID digest is inconsistent")
    if receipt["sample"].get("featureCount") != sample_count:
        raise ValueError("receipt sample count does not match selected OBJECTIDs")
    if receipt.get("sampleEstimatedHeightCount") != 0 or receipt.get("sampleDefaultOrOvertureHeightCount") != 0:
        raise ValueError("receipt includes estimated, default, or Overture sample heights")

    tileset_path = tiles_dir / "tileset.json"
    manifest_path = tiles_dir / "manifest.json"
    tileset = json.loads(tileset_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    tsm = tileset.get("asset", {}).get("extras", {}).get("tsm")
    if not isinstance(tsm, dict) or tsm.get("authorityClass") != "DERIVED":
        raise ValueError("tileset is not marked as derived")
    if tsm.get("engineeringUse") is not False or tsm.get("regulatoryUse") is not False:
        raise ValueError("tileset engineering/regulatory use must already be disabled")

    input_meta = manifest.get("input", {})
    if input_meta.get("featureCount") != sample_count or input_meta.get("tileCount") != sample_count:
        raise ValueError("builder manifest does not account for the complete selected sample")
    if input_meta.get("explicitScreeningEstimateCount") != 0:
        raise ValueError("estimated fallback heights are prohibited in this sample")
    if input_meta.get("screeningFallbackObjectIds") not in ([], None):
        raise ValueError("estimated fallback object IDs are prohibited in this sample")
    source_counts = input_meta.get("heightSources", {})
    expected_counts = receipt["sample"]["heightEvidenceCounts"]
    if {key: source_counts.get(key, 0) for key in ("OBSERVED", "DERIVED")} != expected_counts:
        raise ValueError("builder height provenance counts do not match the selected source receipt")
    if input_meta.get("measuredHeightCount") != sample_count:
        raise ValueError("builder measured-height count does not match the selected sample")
    if source_counts.get("ESTIMATED_FALLBACK_INFORMATIONAL_ONLY", 0) != 0:
        raise ValueError("estimated fallback height count must be zero")

    actual_ids = sorted(_tile_source_ids(tileset.get("root", {})))
    if actual_ids != expected_ids:
        raise ValueError("tileset source IDs do not exactly match the sample receipt")
    if len(actual_ids) != len(set(actual_ids)):
        raise ValueError("tileset contains duplicate source identities")
    tile_provenance_counts = {"OBSERVED": 0, "DERIVED": 0}
    evidence_by_id = {
        item["objectId"]: item
        for item in receipt["sample"].get("heightEvidenceByObjectId", [])
    }
    if set(evidence_by_id) != set(expected_ids) or len(evidence_by_id) != sample_count:
        raise ValueError("receipt lacks one-to-one per-building height evidence")
    for evidence in evidence_by_id.values():
        spread = evidence.get("heightRobustSpreadIndicatorM")
        if not finite_number(spread) or spread < 0 or evidence.get("heightConfidence") not in ("HIGH", "MEDIUM", "LOW"):
            raise ValueError("receipt per-building spread/confidence evidence is invalid")
    tile_children = tileset.get("root", {}).get("children", [])
    if not isinstance(tile_children, list) or len(tile_children) != sample_count:
        raise ValueError("tileset child count does not match the selected sample")
    for child in tile_children:
        tile_meta = child.get("extras", {}).get("tsm", {})
        source_id = tile_meta.get("sourceObjectId")
        provenance = tile_meta.get("heightProvenance")
        if provenance not in ALLOWED_HEIGHT_SOURCES:
            raise ValueError("tile contains a non-source-linked or estimated height")
        evidence = evidence_by_id.get(source_id)
        if evidence is None or evidence["heightProvenance"] != provenance:
            raise ValueError("tile height provenance does not match its per-building receipt")
        tile_meta["sourceRobustSpreadIndicatorM"] = evidence["heightRobustSpreadIndicatorM"]
        tile_meta["heightConfidence"] = evidence["heightConfidence"]
        tile_provenance_counts[provenance] += 1
    if tile_provenance_counts != expected_counts:
        raise ValueError("tile-level height provenance does not match the selected source receipt")
    content = manifest.get("content")
    if not isinstance(content, list) or len(content) != sample_count:
        raise ValueError("builder manifest content list is incomplete")
    actual_glbs = sorted(path.relative_to(tiles_dir).as_posix() for path in tiles_dir.rglob("*.glb"))
    if sorted(content) != actual_glbs or len(actual_glbs) != sample_count:
        raise ValueError("GLB content files do not match the builder manifest")

    vertical_unverified = sum(
        1 for child in tileset.get("root", {}).get("children", [])
        if (child.get("extras", {}).get("tsm", {}).get("verticalPlacementStatus")
            == "NAVD88_AS_ELLIPSOID_UNVERIFIED_PREVIEW")
    )
    receipt_sha = sha256_file(receipt_path)
    tsm.update({
        "sourceObjectIdsReconciled": False,
        "partialSourceInventory": True,
        "sourceInventoryFeatureCount": receipt["sourceInventory"]["featureCount"],
        "sampleFeatureCount": sample_count,
        "visualizationOnly": True,
        "publicationEligible": False,
        "scientificAcceptanceEligible": False,
        "heightEvidenceCounts": receipt["sample"]["heightEvidenceCounts"],
        "heightRobustSpreadIndicatorSummaryM": receipt["sample"]["heightRobustSpreadIndicatorSummaryM"],
        "heightConfidenceCounts": receipt["sample"]["heightConfidenceCounts"],
        "verticalPlacementUnverifiedCount": vertical_unverified,
        "humanReviewStatus": "NOT_REVIEWED",
    })
    manifest.update({
        "preview": {
            "productClass": PRODUCT_CLASS,
            "receiptSha256": receipt_sha,
            "sourceInventoryFeatureCount": receipt["sourceInventory"]["featureCount"],
            "sourceInventoryReceiptSha256": receipt["sourceInventory"]["receiptSha256"],
            "sourceInventoryObjectIdsSha256": receipt["sourceInventory"]["officialSortedObjectIdsSha256"],
            "sourceMergedGeoJsonSha256": receipt["sourceData"]["mergedGeoJsonSha256"],
            "sampleFeatureCount": sample_count,
            "sampleObjectIdsSha256": receipt["sample"]["selectedObjectIdsSha256"],
            "heightEvidenceCounts": receipt["sample"]["heightEvidenceCounts"],
            "heightRobustSpreadIndicatorSummaryM": receipt["sample"]["heightRobustSpreadIndicatorSummaryM"],
            "heightConfidenceCounts": receipt["sample"]["heightConfidenceCounts"],
            "verticalPlacementUnverifiedCount": vertical_unverified,
            "publicationEligible": False,
            "scientificAcceptanceEligible": False,
            "engineeringUse": False,
            "regulatoryUse": False,
            "humanReviewStatus": "NOT_REVIEWED",
        },
        "publicationEligible": False,
        "scientificAcceptanceEligible": False,
        "engineeringUse": False,
        "regulatoryUse": False,
    })
    write_json(tileset_path, tileset)
    write_json(manifest_path, manifest)

    hash_paths = [tileset_path, manifest_path] + [tiles_dir / name for name in actual_glbs]
    sums = "".join(
        f"{sha256_file(path)}  {path.relative_to(tiles_dir).as_posix()}\n"
        for path in sorted(hash_paths, key=lambda item: item.relative_to(tiles_dir).as_posix())
    )
    (tiles_dir / "SHA256SUMS").write_text(sums, encoding="utf-8")
    return {
        "sampleFeatureCount": sample_count,
        "heightEvidenceCounts": receipt["sample"]["heightEvidenceCounts"],
        "verticalPlacementUnverifiedCount": vertical_unverified,
        "receiptSha256": receipt_sha,
        "publicationEligible": False,
        "scientificAcceptanceEligible": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--source-inventory", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--expected-inventory-count", type=int)
    parser.add_argument("--sample-size", type=int, default=30)
    parser.add_argument("--seal-tiles-dir", type=Path)
    args = parser.parse_args()
    if args.seal_tiles_dir:
        result = seal_visualization_tiles(args.seal_tiles_dir, args.receipt)
    else:
        required = (args.input, args.source_inventory, args.output, args.expected_inventory_count)
        if any(value is None for value in required):
            parser.error("--input, --source-inventory, --output and --expected-inventory-count are required")
        result = prepare_sample(
            args.input, args.source_inventory, args.output, args.receipt,
            args.expected_inventory_count, args.sample_size,
        )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
