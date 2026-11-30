#!/usr/bin/env python3
"""FEMA NFHL REST client — Flood Hazard Zones by county envelope (screening)."""
from __future__ import annotations
import argparse, json, urllib.parse, urllib.request
from pathlib import Path
from typing import Any
NFHL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer"
LAYERS = {"flood_hazard_zones": 28, "base_flood_elevations": 16, "firm_panels": 3, "cross_sections": 14}
COUNTY_BBOX = {
  "18129": [-88.12, 37.78, -87.72, 38.20], "21225": [-88.12, 37.55, -87.75, 37.90],
  "21101": [-87.75, 37.70, -87.35, 38.00], "17059": [-88.35, 37.60, -88.00, 37.90],
  "17193": [-88.35, 37.90, -87.95, 38.25], "17185": [-87.95, 38.20, -87.70, 38.50],
}

def query_layer(layer_id, bbox, out_fields="*", result_record_count=200):
    west, south, east, north = bbox
    params = {"f": "json", "where": "1=1", "geometry": f"{west},{south},{east},{north}",
              "geometryType": "esriGeometryEnvelope", "inSR": "4326",
              "spatialRel": "esriSpatialRelIntersects", "outFields": out_fields,
              "returnGeometry": "false", "resultRecordCount": str(result_record_count)}
    url = f"{NFHL}/{layer_id}/query?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=90) as resp:
        return json.loads(resp.read().decode())

def summarize_zones(payload):
    features = payload.get("features") or []
    zones = {}
    for feat in features:
        z = (feat.get("attributes") or {}).get("FLD_ZONE") or "UNKNOWN"
        zones[str(z)] = zones.get(str(z), 0) + 1
    return {"feature_count": len(features), "zone_histogram": zones,
            "exceeded_transfer_limit": bool(payload.get("exceededTransferLimit"))}

def probe_county(fips):
    bbox = COUNTY_BBOX[fips]
    out = {"fips": fips, "bbox_wgs84": bbox}
    try:
        zones = query_layer(LAYERS["flood_hazard_zones"], bbox, out_fields="FLD_ZONE,ZONE_SUBTY,SFHA_TF")
        out["flood_hazard_zones"] = summarize_zones(zones); out["ok"] = True
    except Exception as e:
        out["ok"] = False; out["error"] = str(e)
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fips", action="append")
    ap.add_argument("--manifest-out", type=Path, default=Path("data/fabrics/shared/nfhl_probe.json"))
    args = ap.parse_args()
    fips_list = args.fips or list(COUNTY_BBOX.keys())
    reports = [probe_county(f) for f in fips_list]
    payload = {"service": NFHL, "layers": LAYERS,
               "disclaimer": "Screening only; not a substitute for FIRMette or community determination",
               "counties": reports}
    args.manifest_out.parent.mkdir(parents=True, exist_ok=True)
    args.manifest_out.write_text(json.dumps(payload, indent=2)+"\n", encoding="utf-8")
    print(args.manifest_out)
    ok = sum(1 for r in reports if r.get("ok"))
    print(f"nfhl_ok={ok}/{len(reports)}")
    return 0 if ok == len(reports) else 1

if __name__ == "__main__":
    raise SystemExit(main())
