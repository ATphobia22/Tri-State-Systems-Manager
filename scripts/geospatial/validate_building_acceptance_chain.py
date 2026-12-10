#!/usr/bin/env python3
"""End-to-end acceptance gate for the 23,082-feature Posey building chain.

The gate is intentionally stricter than a file/count smoke test. It verifies
stable source identity, real height provenance, accepted per-feature LOD
outcomes, and exclusion of simulated/scenario records. It never synthesizes
missing measurements. Incomplete diagnostics may be reported with
--allow-incomplete, but that mode must never be used for publication.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

EXPECTED_HEIGHT_SOURCES = {"DERIVED"}
SIMULATED_MARKERS = {"SIMULATED", "SCENARIO", "FORECAST"}
ID_KEYS = ("OBJECTID", "objectid", "igioObjectId", "sourceObjectId", "source_object_id")


def fail(message: str) -> None:
    raise ValueError(message)


def feature_id(properties: dict[str, Any]) -> int:
    """Reject inconsistent source OBJECTID aliases instead of trusting key order.

    Multiple source schemas can supply the same stable identifier. Conflicting
    parseable values indicate identity substitution and cannot enter an accepted
    authoritative building record.
    """
    candidates: list[tuple[str, int]] = []
    for key in ID_KEYS:
        value = properties.get(key)
        if isinstance(value, bool):
            continue
        parsed: int | None = None
        if isinstance(value, (int, float)) and math.isfinite(value) and int(value) == value:
            if value >= 0:
                parsed = int(value)
        elif isinstance(value, str) and value.strip().isdigit():
            parsed = int(value.strip())
        if parsed is not None:
            candidates.append((key, parsed))
    if not candidates:
        fail(f"missing non-negative integer source OBJECTID in properties keys {ID_KEYS}")
    if len({value for _, value in candidates}) != 1:
        fail("conflicting source OBJECTID aliases in building acceptance record")
    return candidates[0][1]


def finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_feature(feature: dict[str, Any], index: int, violations: list[str]) -> int | None:
    props = feature.get("properties")
    if not isinstance(props, dict):
        violations.append(f"feature[{index}]: properties missing or not an object")
        return None
    try:
        sid = feature_id(props)
    except ValueError as exc:
        violations.append(f"feature[{index}]: {exc}")
        sid = None

    # Reject simulation leakage regardless of which provenance field carried it.
    for key in ("authorityClass", "authority_class", "branch", "dataBranch", "stateType", "state_type"):
        value = props.get(key)
        if isinstance(value, str) and value.strip().upper() in SIMULATED_MARKERS:
            violations.append(f"feature[{index}] OBJECTID={sid}: simulated marker {key}={value!r} is not allowed in authoritative building set")
    if props.get("simulated") is True or props.get("isSimulated") is True:
        violations.append(f"feature[{index}] OBJECTID={sid}: simulation boolean is true")

    height_status = props.get("lidarHeightStatus")
    if height_status != "OK":
        violations.append(f"feature[{index}] OBJECTID={sid}: lidarHeightStatus={height_status!r}; no synthetic fallback is permitted")
    else:
        source_class = str(props.get("heightProvenance", props.get("lidarHeightProvenance", ""))).upper()
        if source_class not in EXPECTED_HEIGHT_SOURCES:
            violations.append(f"feature[{index}] OBJECTID={sid}: height provenance must be OBSERVED or DERIVED, got {source_class!r}")
        height_m = props.get("lidarHeightM")
        height_ft = props.get("lidarHeightFt")
        if not finite_number(height_m) or not finite_number(height_ft) or height_m <= 0 or height_m > 100 or height_ft <= 0:
            violations.append(f"feature[{index}] OBJECTID={sid}: height must be finite, positive, and <=100 m in both units")
        elif abs(height_ft - height_m * 3.280839895013123) > 0.1:
            violations.append(f"feature[{index}] OBJECTID={sid}: lidarHeightFt and lidarHeightM disagree by more than 0.1 ft")
        if not finite_number(props.get("lidarGroundElevM")) or not finite_number(props.get("lidarRoofElevM")):
            violations.append(f"feature[{index}] OBJECTID={sid}: ground and roof elevations are required")
        else:
            if finite_number(height_m) and abs((props["lidarRoofElevM"] - props["lidarGroundElevM"]) - height_m) > 0.03:
                violations.append(f"feature[{index}] OBJECTID={sid}: roof-ground delta does not agree with lidarHeightM")
        roof_count = props.get("lidarRoofPoints")
        ground_count = props.get("lidarGroundPoints")
        if type(roof_count) is not int or roof_count < 5:
            violations.append(f"feature[{index}] OBJECTID={sid}: at least 5 qualifying roof points required")
        if type(ground_count) is not int or ground_count < 3:
            violations.append(f"feature[{index}] OBJECTID={sid}: at least 3 qualifying ground points required")
        if not props.get("lidarSource") or not props.get("lidarHeightMethod"):
            violations.append(f"feature[{index}] OBJECTID={sid}: height source and method provenance are required")
        uncertainty = props.get("lidarHeightUncertaintyM")
        confidence = props.get("lidarHeightConfidence")
        if not finite_number(uncertainty) or uncertainty < 0:
            violations.append(f"feature[{index}] OBJECTID={sid}: finite non-negative robust height uncertainty indicator is required")
        if confidence not in ("HIGH", "MEDIUM", "LOW"):
            violations.append(f"feature[{index}] OBJECTID={sid}: lidarHeightConfidence must be HIGH, MEDIUM, or LOW")
        if props.get("heightQuality") == "DERIVED_TREE_MARGIN" and confidence != "LOW":
            violations.append(f"feature[{index}] OBJECTID={sid}: DERIVED_TREE_MARGIN requires LOW confidence")
        if props.get("heightQuality") == "DERIVED_TREE_REJECTED":
            violations.append(f"feature[{index}] OBJECTID={sid}: rejected tree-confounded height cannot be marked lidarHeightStatus=OK")
        if props.get("canopyOcclusionStatus") not in ("POSSIBLE_CANOPY_OCCLUSION", "NO_QUALIFYING_BUILDING_CLASS_POINTS", "NOT_FLAGGED_BY_CLASS_5_SCREEN"):
            violations.append(f"feature[{index}] OBJECTID={sid}: canopy-occlusion screening status is required")
        if props.get("lidarHeightDatum") != "NAVD88" or props.get("lidarHeightDatumVerified") is not True:
            violations.append(f"feature[{index}] OBJECTID={sid}: source-verified NAVD88 vertical datum is required")
        if props.get("lidarHeightUnit") != "ftUS":
            violations.append(f"feature[{index}] OBJECTID={sid}: height units must be US survey feet")
        manifest_hash = props.get("lidarSourceManifestSha256")
        if not isinstance(manifest_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", manifest_hash):
            violations.append(f"feature[{index}] OBJECTID={sid}: source tile manifest SHA-256 is required")
        if props.get("lidarSourceVerticalDatumVerified") is not True:
            violations.append(f"feature[{index}] OBJECTID={sid}: source vertical datum evidence flag is required")
        if props.get("heightIsSurveyAccuracy") is not False:
            violations.append(f"feature[{index}] OBJECTID={sid}: derived height must not claim survey accuracy")

    lod = props.get("achievedLod")
    lod_note = str(props.get("lodNote", ""))
    if type(lod) is not int or lod not in (1, 2):
        violations.append(f"feature[{index}] OBJECTID={sid}: achievedLod must be 1 or 2, got {lod!r}")
    elif lod == 1:
        if not lod_note.strip():
            violations.append(f"feature[{index}] OBJECTID={sid}: LOD1 fallback requires an explicit reason")
    else:
        planes = props.get("roofPlanes")
        if not isinstance(planes, list) or not planes:
            violations.append(f"feature[{index}] OBJECTID={sid}: LOD2 requires at least one reconstructed roof plane")
        else:
            for plane_index, plane in enumerate(planes):
                if not isinstance(plane, dict):
                    violations.append(f"feature[{index}] OBJECTID={sid}: roof plane {plane_index} must be an object")
                    break
                normal, d, inliers = plane.get("normal"), plane.get("d"), plane.get("inlier_count")
                if (not isinstance(normal, list) or len(normal) != 3 or
                    not all(finite_number(v) for v in normal) or
                    not finite_number(d) or type(inliers) is not int or inliers < 100):
                    violations.append(f"feature[{index}] OBJECTID={sid}: roof plane {plane_index} lacks finite plane parameters or 100 inliers")
                    break
    return sid



def is_height_gap_violation(message: str) -> bool:
    """Return true only for the explicit unavailable-height record violation."""
    return ": lidarHeightStatus=" in message and "; no synthetic fallback is permitted" in message

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geojson", required=True, type=Path)
    parser.add_argument("--expected-count", type=int, default=23082)
    parser.add_argument("--source-inventory", type=Path,
                        help="official IGIO inventory receipt used to verify the exact OBJECTID set")
    parser.add_argument("--allow-incomplete", action="store_true",
                        help="diagnostic-only report mode; never use for authoritative publication")
    args = parser.parse_args()

    try:
        data = json.loads(args.geojson.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"FAIL: cannot read GeoJSON: {exc}", file=sys.stderr)
        return 2
    features = data.get("features") if isinstance(data, dict) else None
    if not isinstance(features, list):
        print("FAIL: input must be a GeoJSON FeatureCollection", file=sys.stderr)
        return 2

    violations: list[str] = []
    if len(features) != args.expected_count:
        violations.append(f"feature cardinality {len(features)} != expected {args.expected_count}")
    ids = []
    for index, feature in enumerate(features):
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            violations.append(f"feature[{index}]: invalid GeoJSON Feature")
            continue
        sid = validate_feature(feature, index, violations)
        if sid is not None:
            ids.append(sid)
    counts = Counter(ids)
    duplicates = sorted(sid for sid, count in counts.items() if count != 1)
    if duplicates:
        violations.append(f"source OBJECTIDs are not unique: {len(duplicates)} duplicates, examples={duplicates[:10]}")
    if len(ids) != args.expected_count:
        violations.append(f"valid source OBJECTID count {len(ids)} != expected {args.expected_count}")
    if args.source_inventory is not None:
        try:
            inventory = json.loads(args.source_inventory.read_text(encoding="utf-8"))
            canonical_ids = (json.dumps(sorted(ids), sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\\n").encode("utf-8")
            observed_hash = hashlib.sha256(canonical_ids).hexdigest()
            if inventory.get("source_identity_complete") is not True or inventory.get("official_feature_count") != args.expected_count:
                violations.append("official source inventory is incomplete or has a different feature count")
            if inventory.get("official_sorted_objectids_sha256") != observed_hash:
                violations.append("building OBJECTID set differs from official source inventory digest")
        except Exception as exc:
            violations.append("official source inventory could not be verified: " + type(exc).__name__)

    height_ok = sum(1 for f in features if isinstance(f, dict) and isinstance(f.get("properties"), dict) and f["properties"].get("lidarHeightStatus") == "OK")
    lod2 = sum(1 for f in features if isinstance(f, dict) and isinstance(f.get("properties"), dict) and f["properties"].get("achievedLod") == 2)
    lod1 = sum(1 for f in features if isinstance(f, dict) and isinstance(f.get("properties"), dict) and f["properties"].get("achievedLod") == 1)
    print(json.dumps({
        "expected_features": args.expected_count,
        "actual_features": len(features),
        "unique_valid_objectids": len(set(ids)),
        "height_linked": height_ok,
        "height_unavailable": len(features) - height_ok,
        "lod2": lod2,
        "lod1": lod1,
        "violations": len(violations),
        "diagnostic_only": args.allow_incomplete,
    }, indent=2))
    if violations:
        for item in violations[:50]:
            print(f"FAIL: {item}", file=sys.stderr)
        if len(violations) > 50:
            print(f"... {len(violations) - 50} additional violations omitted", file=sys.stderr)
        # Diagnostic mode only reports gaps; it is not an acceptance pass.
        return 0 if args.allow_incomplete else 1
    print(f"PASS: full {args.expected_count}-feature height, LOD outcome, identity, and authority-isolation chain accepted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
