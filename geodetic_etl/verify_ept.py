#!/usr/bin/env python3
"""Fetch and validate EPT metadata without treating HTTP availability as geodetic proof."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from geodetic_etl.metadata_gate import validate_ept_document

BASE = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public"
MAX_EPT_JSON_BYTES = 8 * 1024 * 1024
PROJECT_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def fetch_ept_metadata(project_name: str, timeout: float = 15.0) -> tuple[dict[str, Any], str]:
    if PROJECT_NAME_RE.fullmatch(project_name) is None:
        raise ValueError("EPT project name contains unsafe characters")
    url = f"{BASE}/{project_name}/ept.json"
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "TSM-Geodetic-Preflight/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        if response.status != 200:
            raise OSError(f"EPT endpoint returned HTTP {response.status}")
        raw = response.read(MAX_EPT_JSON_BYTES + 1)
    if len(raw) > MAX_EPT_JSON_BYTES:
        raise ValueError(f"EPT metadata exceeds {MAX_EPT_JSON_BYTES} bytes")
    document = json.loads(raw.decode("utf-8"))
    if not isinstance(document, dict):
        raise ValueError("EPT metadata root must be a JSON object")
    return document, hashlib.sha256(raw).hexdigest()


def verify_project(project: dict[str, Any], timeout: float) -> bool:
    name = project.get("name")
    if not isinstance(name, str):
        print("FAIL <unnamed>: missing project name", file=sys.stderr)
        return False
    try:
        document, observed_hash = fetch_ept_metadata(name, timeout)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, urllib.error.URLError) as exc:
        print(f"FAIL {name}: EPT metadata retrieval failed: {exc}", file=sys.stderr)
        return False

    valid, findings = validate_ept_document(document, project)
    expected_hash = project.get("ept_json_sha256")
    if not isinstance(expected_hash, str) or expected_hash.lower() != observed_hash:
        findings = (*findings, "EPT_JSON_SHA256_NOT_RECORDED_OR_MISMATCHED")
        valid = False

    srs = document.get("srs")
    horizontal = srs.get("horizontal") if isinstance(srs, dict) else None
    vertical = srs.get("vertical") if isinstance(srs, dict) else None
    if valid:
        print(f"PASS {name}: HTTP=200 horizontal=EPSG:{horizontal} vertical=EPSG:{vertical} sha256={observed_hash}")
        return True

    print(
        f"QUARANTINE {name}: horizontal={horizontal!r} vertical={vertical!r} "
        f"sha256={observed_hash} findings={','.join(findings)}",
        file=sys.stderr,
    )
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=REPOSITORY_ROOT / "data/counties/tri_state_counties.json")
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument("--fips", action="append", help="limit verification to one or more five-digit county FIPS codes")
    args = parser.parse_args()
    if not args.timeout > 0:
        parser.error("--timeout must be positive")
    try:
        data = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"fail-closed: cannot read manifest: {exc}", file=sys.stderr)
        return 2

    checked = 0
    passed = 0
    unavailable = 0
    counties = data.get("counties", [])
    if args.fips:
        counties = [county for county in counties if county.get("fips") in args.fips]
        if not counties:
            print("fail-closed: requested FIPS code is absent from the county manifest", file=sys.stderr)
            return 2
    for county in counties:
        projects = county.get("ept_projects") or []
        if not projects:
            print(f"UNAVAILABLE {county.get('fips', '<unknown>')} {county.get('name', '<unknown>')}: no EPT project")
            unavailable += 1
            continue
        for project in projects:
            checked += 1
            if verify_project(project, args.timeout):
                passed += 1

    print(f"EPT metadata checks: {passed}/{checked} geodetically verified; {unavailable} counties without EPT")
    if checked == 0 or passed != checked or unavailable:
        print("FAIL_CLOSED: no complete geodetically verified county coverage", file=sys.stderr)
        return 1
    print("ALL_EPT_METADATA_AND_VERTICAL_REFERENCE_GATES_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
