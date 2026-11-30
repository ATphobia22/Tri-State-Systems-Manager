#!/usr/bin/env python3
"""KyFromAbove STAC/S3 availability inventory; never asserts geodetic eligibility."""
from __future__ import annotations

import argparse
import json
import math
import os
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

STAC_ROOT = "https://spved5ihrl.execute-api.us-west-2.amazonaws.com"
S3_HTTP = "https://kyfromabove.s3.us-west-2.amazonaws.com"
NATIVE_CRS = "EPSG:3089"
CANONICAL_ENGINEERING_CRS = "EPSG:2966"
COUNTY_BBOX_WGS84: dict[str, list[float]] = {
    "21225": [-88.12, 37.55, -87.75, 37.90],
    "21101": [-87.75, 37.70, -87.35, 38.00],
}


def validate_bbox(bbox: list[float]) -> None:
    if len(bbox) != 4 or not all(math.isfinite(value) for value in bbox):
        raise ValueError("bbox must contain four finite WGS84 coordinates")
    west, south, east, north = bbox
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("bbox is outside valid WGS84 longitude/latitude bounds")


def stac_search(bbox: list[float], collections: list[str] | None = None, limit: int = 50) -> dict[str, Any]:
    validate_bbox(bbox)
    if not 1 <= limit <= 100:
        raise ValueError("STAC search limit must be between 1 and 100")
    body: dict[str, Any] = {"bbox": bbox, "limit": limit}
    if collections:
        body["collections"] = collections
    request = urllib.request.Request(
        f"{STAC_ROOT}/search",
        data=json.dumps(body, separators=(",", ":")).encode("utf-8"),
        headers={"Accept": "application/geo+json, application/json", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("STAC response root must be an object")
    return payload


def list_s3_prefix(prefix: str, max_keys: int = 100) -> list[str]:
    if not 1 <= max_keys <= 1000:
        raise ValueError("S3 max_keys must be between 1 and 1000")
    query = urllib.parse.urlencode({"list-type": "2", "prefix": prefix, "max-keys": str(max_keys)})
    with urllib.request.urlopen(f"{S3_HTTP}/?{query}", timeout=60) as response:
        root = ET.fromstring(response.read())
    return [
        element.text
        for element in root.iter()
        if element.tag.rsplit("}", 1)[-1] == "Key" and element.text is not None
    ]


def probe_stac(fips: str) -> dict[str, Any]:
    bbox = COUNTY_BBOX_WGS84.get(fips)
    if bbox is None:
        raise ValueError(f"unknown county FIPS: {fips}")
    report: dict[str, Any] = {
        "fips": fips,
        "bbox_wgs84": bbox,
        "native_crs": NATIVE_CRS,
        "canonical_engineering_crs": CANONICAL_ENGINEERING_CRS,
        "source_metadata_verified": False,
        "vertical_reference_verified": False,
        "processing_allowed": False,
        "certification_status": "QUARANTINED",
    }
    try:
        result = stac_search(bbox, limit=20)
    except (urllib.error.URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        report["endpoint_available"] = False
        report["error"] = str(exc)
        report["features"] = 0
        return report

    features = result.get("features") or []
    number_matched = result.get("numberMatched")
    if isinstance(number_matched, int) and number_matched >= 0:
        count = number_matched
    elif isinstance(features, list):
        count = len(features)
    else:
        raise ValueError("STAC response features/numberMatched have invalid types")
    report["endpoint_available"] = True
    report["features"] = count
    report["sample_ids"] = [
        feature["id"]
        for feature in features[:5]
        if isinstance(feature, dict) and isinstance(feature.get("id"), str)
    ] if isinstance(features, list) else []
    return report


def write_json_atomic(destination: Path, payload: dict[str, Any]) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            json.dump(payload, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, destination)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def build_manifest() -> dict[str, Any]:
    reports = [probe_stac(fips) for fips in ("21225", "21101")]
    try:
        dem_keys = list_s3_prefix("elevation/DEM/", 30)
        s3_status = "AVAILABLE"
    except (urllib.error.URLError, TimeoutError, OSError, ET.ParseError, ValueError) as exc:
        dem_keys = []
        s3_status = f"UNAVAILABLE: {exc}"
    return {
        "source": "KyFromAbove STAC/S3 endpoint inventory",
        "stac": STAC_ROOT,
        "s3_http": S3_HTTP,
        "native_crs": NATIVE_CRS,
        "canonical_engineering_crs": CANONICAL_ENGINEERING_CRS,
        "source_metadata_status": "UNVERIFIED",
        "vertical_datum": "UNKNOWN",
        "vertical_datum_verified": False,
        "geoid_model": "UNKNOWN",
        "vertical_reference_status": "UNVERIFIED",
        "processing_allowed": False,
        "certification_status": "QUARANTINED",
        "availability_only": True,
        "counties": reports,
        "s3_inventory_status": s3_status,
        "s3_dem_sample_keys": dem_keys[:20],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest-out", type=Path, default=Path("data/fabrics/ky/kyfromabove_probe.json"))
    parser.add_argument("--fips", choices=sorted(COUNTY_BBOX_WGS84))
    args = parser.parse_args()
    try:
        payload = probe_stac(args.fips) if args.fips else build_manifest()
        if args.fips:
            print(json.dumps(payload, indent=2, sort_keys=True))
        else:
            write_json_atomic(args.manifest_out, payload)
            print(args.manifest_out)
    except (OSError, ValueError, ET.ParseError) as exc:
        parser.exit(2, f"fail-closed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
