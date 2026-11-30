#!/usr/bin/env python3
"""Build a visualization-only tile input from accepted source-height features.

The source FeatureCollection is never modified. Excluded source IDs are
represented by a deterministic digest and status counts in the coverage receipt.
The resulting tiles are always marked non-publishable and non-engineering.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any


def finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def filter_height_linked(
    source_path: Path,
    output_path: Path,
    coverage_path: Path,
    expected_count: int,
    expected_linked_count: int,
) -> dict[str, Any]:
    raw = source_path.read_bytes()
    data = json.loads(raw)
    features = data.get("features") if isinstance(data, dict) else None
    if not isinstance(features, list):
        raise ValueError("input must be a GeoJSON FeatureCollection")
    if expected_count <= 0 or expected_linked_count <= 0:
        raise ValueError("source and height-linked feature counts must both be positive")
    if len(features) != expected_count:
        raise ValueError(f"source feature count {len(features)} != expected {expected_count}")

    included: list[dict[str, Any]] = []
    excluded_ids: list[str] = []
    excluded_statuses: Counter[str] = Counter()

    for index, feature in enumerate(features):
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise ValueError(f"feature[{index}] is not a GeoJSON Feature")
        props = feature.get("properties")
        if not isinstance(props, dict):
            raise ValueError(f"feature[{index}] has no properties object")

        status = props.get("lidarHeightStatus")
        if status != "OK":
            object_id = props.get("igioObjectId", props.get("OBJECTID", props.get("sourceObjectId")))
            if object_id is None:
                raise ValueError(f"feature[{index}] unavailable-height record has no source OBJECTID")
            excluded_ids.append(str(object_id))
            excluded_statuses[str(status)] += 1
            continue

        provenance = str(props.get("heightProvenance", props.get("lidarHeightProvenance", ""))).upper()
        if provenance not in {"OBSERVED", "DERIVED"}:
            raise ValueError(f"feature[{index}] heightProvenance must be OBSERVED or DERIVED")
        height_m = props.get("lidarHeightM")
        height_ft = props.get("lidarHeightFt")
        if not finite_number(height_m) or not finite_number(height_ft) or height_m <= 0 or height_ft <= 0:
            raise ValueError(f"feature[{index}] has no finite positive source-derived height in both units")
        if abs(height_ft - height_m * 3.280839895013123) > 0.1:
            raise ValueError(f"feature[{index}] height units disagree by more than 0.1 ft")
        included.append(feature)

    if len(included) != expected_linked_count:
        raise ValueError(
            f"height-linked feature count {len(included)} != expected {expected_linked_count}"
        )
    if len(included) + len(excluded_ids) != expected_count:
        raise ValueError("included and excluded feature counts do not reconcile")

    excluded_ids_digest = hashlib.sha256(
        (json.dumps(sorted(excluded_ids), separators=(",", ":"), ensure_ascii=False) + "\n").encode()
    ).hexdigest()
    output_data = dict(data)
    output_data["features"] = included
    output_bytes = (json.dumps(output_data, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(output_bytes)

    unavailable = len(excluded_ids)
    gap_pct = (100.0 * unavailable / expected_count) if expected_count else 0.0
    receipt = {
        "schemaVersion": 1,
        "sourceFeatureCount": expected_count,
        "heightLinkedFeatureCount": len(included),
        "heightUnavailableFeatureCount": unavailable,
        "heightGapPercent": round(gap_pct, 6),
        "coverageClass": "COMPLETE_HEIGHT_LINKAGE" if unavailable == 0 else "PARTIAL_HEIGHT_LINKAGE",
        "excludedStatusCounts": dict(sorted(excluded_statuses.items())),
        "excludedObjectIdsSha256": excluded_ids_digest,
        "sourceGeoJsonSha256": hashlib.sha256(raw).hexdigest(),
        "filteredGeoJsonSha256": hashlib.sha256(output_bytes).hexdigest(),
        "publicationEligible": False,
        "engineeringUse": False,
        "regulatoryUse": False,
        "note": "Visualization-only subset. Unavailable source-height features are excluded, never assigned synthetic heights.",
    }
    coverage_path.parent.mkdir(parents=True, exist_ok=True)
    coverage_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--coverage-out", required=True, type=Path)
    parser.add_argument("--expected-count", required=True, type=int)
    parser.add_argument("--expected-linked-count", required=True, type=int)
    args = parser.parse_args()
    try:
        receipt = filter_height_linked(
            args.input, args.output, args.coverage_out,
            args.expected_count, args.expected_linked_count,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.exit(2, f"FAIL-CLOSED: {exc}\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
