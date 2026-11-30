#!/usr/bin/env python3
"""Generate PDAL EPT pipelines for Tri-State counties (ASPRS classification)."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from typing import Any
USGS_EPT_BASE = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public"
CANONICAL_CRS = "EPSG:26916"
GROUND_ONLY = "Classification[2:2]"
BUILDING_ONLY = "Classification[6:6]"
FIRST_RETURN = "ReturnNumber[1:1]"

def bounds_string(bbox_3857):
    xmin, ymin, xmax, ymax = bbox_3857
    return f"([{xmin}, {xmax}], [{ymin}, {ymax}])"

def ept_url(project):
    return f"{USGS_EPT_BASE}/{project}/ept.json"

def project_name(proj):
    return proj["name"] if isinstance(proj, dict) else str(proj)

def stage_ept(county, project):
    return {"type": "readers.ept", "filename": ept_url(project),
            "bounds": bounds_string(county["bbox_3857"]), "threads": 8, "requests": 24,
            "ignore_unreadable": False}

def pipeline_ground(county, project):
    fips, name = county["fips"], county["name"].lower().replace(" ", "_")
    return {"description": f"{county['state']}-{county['name']} ASPRS class 2 ground DEM 1m",
            "pipeline": [stage_ept(county, project),
                         {"type": "filters.range", "limits": GROUND_ONLY},
                         {"type": "filters.reprojection", "out_srs": CANONICAL_CRS},
                         {"type": "writers.gdal", "filename": f"data/dem/{name}_{fips}_ground_1m.tif",
                          "gdaldriver": "GTiff", "resolution": 1.0, "output_type": "idw",
                          "radius": 2.5, "nodata": -9999.0, "data_type": "float32"}]}

def pipeline_dsm(county, project):
    fips, name = county["fips"], county["name"].lower().replace(" ", "_")
    return {"description": f"{county['state']}-{county['name']} first-return DSM 1m",
            "pipeline": [stage_ept(county, project),
                         {"type": "filters.range", "limits": FIRST_RETURN},
                         {"type": "filters.reprojection", "out_srs": CANONICAL_CRS},
                         {"type": "writers.gdal", "filename": f"data/dem/{name}_{fips}_dsm_1m.tif",
                          "gdaldriver": "GTiff", "resolution": 1.0, "output_type": "max",
                          "radius": 2.0, "nodata": -9999.0, "data_type": "float32"}]}

def pipeline_buildings(county, project):
    fips, name = county["fips"], county["name"].lower().replace(" ", "_")
    return {"description": f"{county['state']}-{county['name']} ASPRS class 6 buildings LAZ",
            "pipeline": [stage_ept(county, project),
                         {"type": "filters.range", "limits": BUILDING_ONLY},
                         {"type": "filters.reprojection", "out_srs": CANONICAL_CRS},
                         {"type": "writers.las", "filename": f"data/lidar/{name}_{fips}_buildings.laz",
                          "compression": True, "forward": "all"}]}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=Path("data/counties/tri_state_counties.json"))
    ap.add_argument("--out-dir", type=Path, default=Path("scripts/geospatial/counties"))
    ap.add_argument("--fips", action="append")
    args = ap.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if manifest.get("canonical_horizontal_crs") != CANONICAL_CRS:
        print("fail-closed: CRS", file=sys.stderr); return 1
    args.out_dir.mkdir(parents=True, exist_ok=True)
    written = skipped = 0
    for county in manifest["counties"]:
        if args.fips and county["fips"] not in args.fips: continue
        projects = county.get("ept_projects") or []
        if not projects or county.get("runnable") is False:
            print(f"SKIP {county['fips']} EPT_UNAVAILABLE", file=sys.stderr); skipped += 1; continue
        project = project_name(projects[0])
        for kind, builder in (("ground", pipeline_ground), ("dsm", pipeline_dsm), ("buildings", pipeline_buildings)):
            out = args.out_dir / f"pdal_{county['fips']}_{kind}.json"
            out.write_text(json.dumps(builder(county, project), indent=2) + "\n", encoding="utf-8")
            written += 1; print(out)
    print(f"wrote {written}; skipped {skipped}"); return 0

if __name__ == "__main__":
    raise SystemExit(main())
