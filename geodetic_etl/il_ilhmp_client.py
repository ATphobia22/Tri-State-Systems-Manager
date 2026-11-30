#!/usr/bin/env python3
"""Illinois Height Modernization fabric — ISGS clearinghouse + verified USGS EPT."""
from __future__ import annotations
import argparse, json, urllib.request
from pathlib import Path
from typing import Any
CLEARINGHOUSE = "https://clearinghouse.isgs.illinois.edu"
LIDAR_PAGE = f"{CLEARINGHOUSE}/data/elevation/lidar/"
COUNTY_COLLECTIONS = {
  "17059": [
    {"year": 2011, "product": "LAS", "portal": LIDAR_PAGE, "note": "ILHMP Gallatin 2011"},
    {"year": 2020, "product": "LAS", "portal": LIDAR_PAGE, "note": "ILHMP Gallatin 2020"},
    {"year": 2011, "product": "DTM_DSM", "portal": LIDAR_PAGE},
  ],
  "17185": [
    {"year": 2014, "product": "EPT", "name": "USGS_LPC_IL_District7_Wabash_2014_LAS_2017",
     "ept": "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/USGS_LPC_IL_District7_Wabash_2014_LAS_2017/ept.json"},
    {"year": 2012, "product": "Wabash_River_special", "portal": LIDAR_PAGE},
  ],
  "17193": [
    {"year": 2014, "product": "EPT_adjacent", "name": "USGS_LPC_IL_District7_Edwards_2014_LAS_2017",
     "ept": "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/USGS_LPC_IL_District7_Edwards_2014_LAS_2017/ept.json",
     "note": "adjacent Edwards — verify bounds"},
    {"year": 2014, "product": "EPT_adjacent", "name": "USGS_LPC_IL_District7_Wayne_2014_LAS_2018",
     "ept": "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/USGS_LPC_IL_District7_Wayne_2014_LAS_2018/ept.json"},
  ],
}

def probe_ept(url, timeout=15.0):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r: return int(r.status)
    except Exception: return 0

def build_manifest():
    counties = {}
    for fips, items in COUNTY_COLLECTIONS.items():
        live = []
        for it in items:
            row = dict(it)
            if "ept" in row: row["ept_json_http"] = probe_ept(row["ept"])
            live.append(row)
        counties[fips] = live
    return {"source": "ILHMP ISGS + USGS EPT", "portal": LIDAR_PAGE, "canonical_crs": "EPSG:26916",
            "vertical_datum": "NAVD88", "counties": counties,
            "gallatin_note": "No usgs-lidar-public EPT; use ILHMP clearinghouse LAS then PDAL readers.las"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest-out", type=Path, default=Path("data/fabrics/il/ilhmp_manifest.json"))
    args = ap.parse_args()
    payload = build_manifest()
    args.manifest_out.parent.mkdir(parents=True, exist_ok=True)
    args.manifest_out.write_text(json.dumps(payload, indent=2)+"\n", encoding="utf-8")
    print(args.manifest_out); return 0

if __name__ == "__main__":
    raise SystemExit(main())
