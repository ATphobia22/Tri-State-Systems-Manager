#!/usr/bin/env python3
"""Generate optimized PDAL EPT pipelines per Tri-State county (IN/KY/IL)."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from typing import Any
USGS_EPT_BASE = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public"
CANONICAL_CRS = "EPSG:26916"

def bounds_string(bbox_3857: list[float]) -> str:
    xmin, ymin, xmax, ymax = bbox_3857
    return f"([{xmin}, {xmax}], [{ymin}, {ymax}])"

def ept_url(project: str) -> str:
    return f"{USGS_EPT_BASE}/{project}/ept.json"

def pipeline_ground(county: dict[str, Any], project: str) -> dict[str, Any]:
    fips, name = county["fips"], county["name"].lower().replace(" ", "_")
    return {"description": f"{county['state']}-{county['name']} ground DEM 1m", "pipeline": [
        {"type": "readers.ept", "filename": ept_url(project), "bounds": bounds_string(county["bbox_3857"]), "threads": 8, "requests": 24, "ignore_unreadable": False},
        {"type": "filters.range", "limits": "Classification[2:2]"},
        {"type": "filters.reprojection", "out_srs": CANONICAL_CRS},
        {"type": "writers.gdal", "filename": f"data/dem/{name}_{fips}_ground_1m.tif", "gdaldriver": "GTiff", "resolution": 1.0, "output_type": "idw", "radius": 2.5, "nodata": -9999.0, "data_type": "float32"},
    ]}

def pipeline_dsm(county: dict[str, Any], project: str) -> dict[str, Any]:
    fips, name = county["fips"], county["name"].lower().replace(" ", "_")
    return {"description": f"{county['state']}-{county['name']} DSM 1m", "pipeline": [
        {"type": "readers.ept", "filename": ept_url(project), "bounds": bounds_string(county["bbox_3857"]), "threads": 8, "requests": 24, "ignore_unreadable": False},
        {"type": "filters.range", "limits": "ReturnNumber[1:1]"},
        {"type": "filters.reprojection", "out_srs": CANONICAL_CRS},
        {"type": "writers.gdal", "filename": f"data/dem/{name}_{fips}_dsm_1m.tif", "gdaldriver": "GTiff", "resolution": 1.0, "output_type": "max", "radius": 2.0, "nodata": -9999.0, "data_type": "float32"},
    ]}

def pipeline_buildings(county: dict[str, Any], project: str) -> dict[str, Any]:
    fips, name = county["fips"], county["name"].lower().replace(" ", "_")
    return {"description": f"{county['state']}-{county['name']} class 6 LAZ", "pipeline": [
        {"type": "readers.ept", "filename": ept_url(project), "bounds": bounds_string(county["bbox_3857"]), "threads": 8, "requests": 24, "ignore_unreadable": False},
        {"type": "filters.range", "limits": "Classification[6:6]"},
        {"type": "filters.reprojection", "out_srs": CANONICAL_CRS},
        {"type": "writers.las", "filename": f"data/lidar/{name}_{fips}_buildings.laz", "compression": True, "forward": "all"},
    ]}

def validate_county(c: dict[str, Any]) -> None:
    for k in ("fips", "name", "state", "bbox_3857", "ept_projects"):
        if k not in c: raise SystemExit(f"fail-closed: missing {k}")
    if len(c["bbox_3857"]) != 4: raise SystemExit("fail-closed: bbox_3857")

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=Path("data/counties/tri_state_counties.json"))
    ap.add_argument("--out-dir", type=Path, default=Path("scripts/geospatial/counties"))
    ap.add_argument("--fips", action="append")
    args = ap.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if manifest.get("canonical_horizontal_crs") != CANONICAL_CRS:
        print("fail-closed: CRS", file=sys.stderr); return 1
    args.out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for county in manifest["counties"]:
        if args.fips and county["fips"] not in args.fips: continue
        validate_county(county)
        project = county["ept_projects"][0]
        for kind, builder in (("ground", pipeline_ground), ("dsm", pipeline_dsm), ("buildings", pipeline_buildings)):
            out = args.out_dir / f"pdal_{county['fips']}_{kind}.json"
            out.write_text(json.dumps(builder(county, project), indent=2) + "\n", encoding="utf-8")
            n += 1; print(out)
    print(f"wrote {n}"); return 0

if __name__ == "__main__":
    raise SystemExit(main())
