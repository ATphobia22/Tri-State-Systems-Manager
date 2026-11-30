#!/usr/bin/env python3
"""Illinois Height Modernization endpoint inventory; never asserts geodetic eligibility."""
from __future__ import annotations

import argparse
import json
import os
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

CLEARINGHOUSE = "https://clearinghouse.isgs.illinois.edu"
LIDAR_PAGE = f"{CLEARINGHOUSE}/data/elevation/lidar/"
CANONICAL_ENGINEERING_CRS = "EPSG:2966"
COUNTY_COLLECTIONS: dict[str, list[dict[str, Any]]] = {
    "17059": [
        {"year": 2011, "product": "LAS", "portal": LIDAR_PAGE, "note": "ILHMP Gallatin 2011"},
        {"year": 2020, "product": "LAS", "portal": LIDAR_PAGE, "note": "ILHMP Gallatin 2020"},
        {"year": 2011, "product": "DTM_DSM", "portal": LIDAR_PAGE},
    ],
    "17185": [
        {
            "year": 2014,
            "product": "EPT",
            "name": "USGS_LPC_IL_District7_Wabash_2014_LAS_2017",
            "ept": f"{'https://s3-us-west-2.amazonaws.com/usgs-lidar-public'}/USGS_LPC_IL_District7_Wabash_2014_LAS_2017/ept.json",
        },
        {"year": 2012, "product": "Wabash_River_special", "portal": LIDAR_PAGE},
    ],
    "17193": [
        {
            "year": 2014,
            "product": "EPT_adjacent",
            "name": "USGS_LPC_IL_District7_Edwards_2014_LAS_2017",
            "ept": f"{'https://s3-us-west-2.amazonaws.com/usgs-lidar-public'}/USGS_LPC_IL_District7_Edwards_2014_LAS_2017/ept.json",
            "note": "adjacent Edwards — verify bounds before use",
        },
        {
            "year": 2014,
            "product": "EPT_adjacent",
            "name": "USGS_LPC_IL_District7_Wayne_2014_LAS_2018",
            "ept": f"{'https://s3-us-west-2.amazonaws.com/usgs-lidar-public'}/USGS_LPC_IL_District7_Wayne_2014_LAS_2018/ept.json",
        },
    ],
}


def probe_ept(url: str, timeout: float = 15.0) -> int:
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "TSM-ILHMP-Availability/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return int(response.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return 0


def build_manifest(timeout: float = 15.0) -> dict[str, Any]:
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    counties: dict[str, list[dict[str, Any]]] = {}
    for fips, items in COUNTY_COLLECTIONS.items():
        live: list[dict[str, Any]] = []
        for item in items:
            row = dict(item)
            row["source_metadata_verified"] = False
            row["vertical_reference_verified"] = False
            row["processing_allowed"] = False
            if "ept" in row:
                status = probe_ept(row["ept"], timeout)
                row["last_observed_http_status"] = status
                row["endpoint_available"] = status == 200
            live.append(row)
        counties[fips] = live
    return {
        "source": "ILHMP ISGS + USGS EPT endpoint inventory",
        "portal": LIDAR_PAGE,
        "canonical_engineering_crs": CANONICAL_ENGINEERING_CRS,
        "source_metadata_status": "UNVERIFIED",
        "horizontal_crs_verified": False,
        "vertical_datum": "UNKNOWN",
        "vertical_datum_verified": False,
        "geoid_model": "UNKNOWN",
        "vertical_reference_status": "UNVERIFIED",
        "processing_allowed": False,
        "certification_status": "QUARANTINED",
        "availability_only": True,
        "counties": counties,
        "gallatin_note": "No usgs-lidar-public EPT was inventoried; clearinghouse LAS still requires explicit CRS, NAVD88/GEOID18 evidence, and SHA-256 provenance before processing.",
    }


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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest-out", type=Path, default=Path("data/fabrics/il/ilhmp_manifest.json"))
    parser.add_argument("--timeout", type=float, default=15.0)
    args = parser.parse_args()
    try:
        payload = build_manifest(args.timeout)
        write_json_atomic(args.manifest_out, payload)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"fail-closed: {exc}\n")
    print(args.manifest_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
