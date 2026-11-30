#!/usr/bin/env python3
"""KyFromAbove public fabric client (STAC + S3). Native EPSG:3089 → TSM engineering EPSG:2966."""
from __future__ import annotations
import argparse, json, re, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from typing import Any
STAC_ROOT = "https://spved5ihrl.execute-api.us-west-2.amazonaws.com"
S3_HTTP = "https://kyfromabove.s3.us-west-2.amazonaws.com"
NATIVE_CRS = "EPSG:3089"
CANONICAL_CRS = "EPSG:2966"
COUNTY_BBOX_WGS84 = {"21225": [-88.12, 37.55, -87.75, 37.90], "21101": [-87.75, 37.70, -87.35, 38.00]}

def stac_search(bbox, collections=None, limit=50):
    body = {"bbox": bbox, "limit": limit}
    if collections: body["collections"] = collections
    req = urllib.request.Request(f"{STAC_ROOT}/search", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode())

def list_s3_prefix(prefix, max_keys=100):
    q = urllib.parse.urlencode({"list-type": "2", "prefix": prefix, "max-keys": str(max_keys)})
    with urllib.request.urlopen(f"{S3_HTTP}/?{q}", timeout=60) as resp:
        text = resp.read().decode()
    return re.findall(r"<Key>([^<]+)</Key>", text)

def probe_stac(fips):
    bbox = COUNTY_BBOX_WGS84.get(fips)
    if not bbox: raise SystemExit(f"unknown FIPS {fips}")
    try:
        result = stac_search(bbox, limit=20)
    except Exception as e:
        return {"fips": fips, "ok": False, "error": str(e), "features": 0}
    features = result.get("features") or []
    n = result.get("numberMatched", len(features) if isinstance(features, list) else 0)
    return {"fips": fips, "ok": True, "bbox": bbox, "native_crs": NATIVE_CRS, "canonical_crs": CANONICAL_CRS, "features": n,
            "sample_ids": [f.get("id") for f in (features[:5] if isinstance(features, list) else []) if isinstance(f, dict)]}

def write_county_manifest(out: Path):
    reports = [probe_stac(f) for f in ("21225", "21101")]
    try: dem_keys = list_s3_prefix("elevation/DEM/", 30)
    except Exception as e: dem_keys = [f"ERROR:{e}"]
    payload = {"source": "KyFromAbove", "stac": STAC_ROOT, "s3_http": S3_HTTP, "native_crs": NATIVE_CRS,
               "canonical_crs": CANONICAL_CRS, "counties": reports, "s3_dem_sample_keys": dem_keys[:20]}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8"); print(out)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--manifest-out", type=Path, default=Path("data/fabrics/ky/kyfromabove_probe.json"))
    ap.add_argument("--fips", default=None)
    args = ap.parse_args()
    if args.fips: print(json.dumps(probe_stac(args.fips), indent=2))
    else: write_county_manifest(args.manifest_out)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
