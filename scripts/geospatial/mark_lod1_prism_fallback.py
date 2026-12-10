#!/usr/bin/env python3
"""Apply an explicit LOD1 prism classification before the current 3D Tiles emitter.

The production mesh generator emits flat-roof LOD1 prisms. EPT-derived roof
planes are diagnostic only and are not consumed by that emitter. This script
therefore never labels a source feature LOD2.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

from extract_derived_heights_copc import ExtractionError, canonical, validate_inventory

LOD1_NOTE = (
    "LOD1 prism emitted; current 3D Tiles mesh generator does not consume "
    "LOD2 roof-plane geometry. EPT roof-plane candidates remain diagnostic only."
)


class LodFallbackError(ValueError):
    """The input does not satisfy the verified height and source identity contract."""


def apply_lod1_fallback(document: dict[str, Any], expected_count: int, official_id_sha256: str) -> dict[str, Any]:
    features = document.get("features")
    if document.get("type") != "FeatureCollection" or not isinstance(features, list):
        raise LodFallbackError("Input must be a GeoJSON FeatureCollection")
    if len(features) != expected_count:
        raise LodFallbackError("Feature count differs from the official source inventory")
    ids: list[int] = []
    for index, feature in enumerate(features):
        props = feature.get("properties") if isinstance(feature, dict) else None
        if not isinstance(props, dict):
            raise LodFallbackError(f"Feature {index} has no properties object")
        oid = props.get("igioObjectId", props.get("objectid", props.get("OBJECTID")))
        if type(oid) is not int or oid < 0:
            raise LodFallbackError(f"Feature {index} has no valid official OBJECTID")
        ids.append(oid)
        if props.get("lidarHeightStatus") != "OK" or props.get("heightProvenance") != "DERIVED":
            raise LodFallbackError(f"OBJECTID={oid} has no source-derived COPC height")
        if (props.get("lidarHeightDatum") != "NAVD88"
                or props.get("lidarHeightDatumVerified") is not True
                or props.get("lidarHeightUnit") != "ftUS"
                or props.get("lidarSourceVerticalDatumVerified") is not True):
            raise LodFallbackError(f"OBJECTID={oid} lacks verified NAVD88/ftUS source metadata")
        height_ft = props.get("lidarHeightFt")
        height_m = props.get("lidarHeightM")
        if (type(height_ft) not in (int, float) or not math.isfinite(height_ft)
                or type(height_m) not in (int, float) or not math.isfinite(height_m)
                or height_ft <= 0 or height_m <= 0
                or abs(height_ft - height_m * 3.280839895013123) > 0.1):
            raise LodFallbackError(f"OBJECTID={oid} has inconsistent or invalid height units")
        if not isinstance(props.get("lidarSourceManifestSha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", props["lidarSourceManifestSha256"]):
            raise LodFallbackError(f"OBJECTID={oid} lacks source tile manifest provenance")
        if props.get("heightIsSurveyAccuracy") is not False:
            raise LodFallbackError(f"OBJECTID={oid} incorrectly claims survey accuracy")
        if "roofPlanes" in props:
            diagnostic = props.pop("roofPlanes")
            props["roofPlaneDiagnostics"] = diagnostic
            props["roofPlaneDiagnosticStatus"] = "UNVERIFIED_EPT_Z_NOT_RENDERED"
        props["achievedLod"] = 1
        props["lodNote"] = LOD1_NOTE
        props["renderedGeometryLod"] = 1
        props["renderedGeometryClass"] = "LOD1_PRISM"
        props["authorityClass"] = "DERIVED"
        props["engineeringUse"] = False
        props["regulatoryUse"] = False
        props["surveyGrade"] = False
    if len(ids) != len(set(ids)):
        raise LodFallbackError("Official OBJECTIDs are duplicated")
    observed_hash = hashlib.sha256(canonical(sorted(ids))).hexdigest()
    if observed_hash != official_id_sha256:
        raise LodFallbackError("Feature OBJECTID set differs from official source inventory")
    document["tsmLodEmissionContract"] = {
        "schemaVersion": "tsm.lod-emission-contract.v1",
        "emittedLod": 1,
        "geometryClass": "LOD1_PRISM",
        "sourceFeatureCount": expected_count,
        "officialSortedObjectIdsSha256": official_id_sha256,
        "lod2RoofPlanesRendered": False,
        "engineeringUse": False,
        "regulatoryUse": False,
    }
    return document


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geojson", required=True, type=Path)
    parser.add_argument("--source-inventory", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--expected-count", required=True, type=int)
    args = parser.parse_args()
    try:
        if args.out.exists() or args.out.is_symlink():
            raise LodFallbackError("Refusing to overwrite existing output")
        document = json.loads(args.geojson.read_text(encoding="utf-8"))
        expected, official_hash, _, inventory_file_sha = validate_inventory(args.source_inventory, document)
        if expected != args.expected_count:
            raise LodFallbackError("CLI expected count differs from the official source inventory")
        result = apply_lod1_fallback(document, expected, official_hash)
        result["tsmLodEmissionContract"]["sourceInventoryFileSha256"] = inventory_file_sha
        data = canonical(result)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        args.out.with_suffix(args.out.suffix + ".sha256").write_text(
            f"{digest}  {args.out.name}\n", encoding="ascii"
        )
        print(json.dumps({
            "status": "LOD1_PRISM_SOURCE_HEIGHT_ACCEPTED",
            "sourceFeatureCount": expected,
            "emittedLod": 1,
            "lod2RoofPlanesRendered": False,
            "outputSha256": digest,
            "engineeringUse": False,
        }, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, ExtractionError, LodFallbackError) as exc:
        print("LOD fallback rejected: " + type(exc).__name__ + ": " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
