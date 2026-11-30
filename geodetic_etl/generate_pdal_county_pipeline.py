#!/usr/bin/env python3
"""Generate compound-CRS PDAL pipelines only for independently verified EPT sources."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from geodetic_etl.metadata_gate import is_geodetically_runnable

USGS_EPT_BASE = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public"
CANONICAL_HORIZONTAL_CRS = "EPSG:2966"
CANONICAL_VERTICAL_CRS = "5703"
SOURCE_COMPOUND_CRS = "EPSG:3857+5703"
TARGET_COMPOUND_CRS = f"{CANONICAL_HORIZONTAL_CRS}+{CANONICAL_VERTICAL_CRS}"
GROUND_ONLY = "Classification[2:2]"
BUILDING_ONLY = "Classification[6:6]"
FIRST_RETURN = "ReturnNumber[1:1]"


def bounds_string(bbox_3857: list[float] | tuple[float, float, float, float]) -> str:
    if len(bbox_3857) != 4:
        raise ValueError("bbox_3857 must contain xmin, ymin, xmax, ymax")
    xmin, ymin, xmax, ymax = (float(value) for value in bbox_3857)
    if not all(math.isfinite(value) for value in (xmin, ymin, xmax, ymax)):
        raise ValueError("bbox_3857 values must be finite")
    if xmin >= xmax or ymin >= ymax:
        raise ValueError("bbox_3857 must have positive area")
    return f"([{xmin}, {xmax}], [{ymin}, {ymax}])"


def project_name(project: dict[str, Any]) -> str:
    name = project.get("name")
    if not isinstance(name, str) or re.fullmatch(r"[A-Za-z0-9_-]+", name) is None:
        raise ValueError("EPT project name is missing or contains unsafe characters")
    return name


def ept_url(project: dict[str, Any]) -> str:
    return f"{USGS_EPT_BASE}/{project_name(project)}/ept.json"


def stage_ept(county: dict[str, Any], project: dict[str, Any], index: int) -> dict[str, Any]:
    if not is_geodetically_runnable(project):
        raise ValueError(f"EPT project {project.get('name', '<unnamed>')} lacks verified CRS/datum evidence")
    return {
        "type": "readers.ept",
        "filename": ept_url(project),
        "bounds": bounds_string(county["bbox_3857"]),
        "threads": 8,
        "requests": 24,
        "ignore_unreadable": False,
        "tag": f"ept_source_{index}",
    }


def source_stages(county: dict[str, Any], projects: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str]:
    if not projects:
        raise ValueError("county has no EPT projects")
    stages = [stage_ept(county, project, index) for index, project in enumerate(projects)]
    source_tags = [stage["tag"] for stage in stages]
    if len(source_tags) == 1:
        return stages, source_tags[0]
    stages.append({
        "type": "filters.merge",
        "inputs": source_tags,
        "tag": "merged_ept_sources",
    })
    return stages, "merged_ept_sources"


def processing_stages(input_tag: str, limits: str) -> list[dict[str, Any]]:
    return [
        {
            "type": "filters.range",
            "limits": limits,
            "inputs": [input_tag],
            "tag": "classified_points",
        },
        {
            "type": "filters.reprojection",
            "in_srs": SOURCE_COMPOUND_CRS,
            "out_srs": TARGET_COMPOUND_CRS,
            "inputs": ["classified_points"],
            "tag": "canonical_compound_crs",
        },
    ]


def pipeline_ground(county: dict[str, Any], projects: list[dict[str, Any]]) -> dict[str, Any]:
    fips, name = county["fips"], county["name"].lower().replace(" ", "_")
    stages, source_tag = source_stages(county, projects)
    stages.extend(processing_stages(source_tag, GROUND_ONLY))
    stages.append({
        "type": "writers.gdal",
        "filename": f"data/dem/{name}_{fips}_ground_1m.tif",
        "gdaldriver": "GTiff",
        "resolution": 3.280833333333333,
        "output_type": "idw",
        "radius": 8.202083333333333,
        "nodata": -9999.0,
        "data_type": "float32",
        "inputs": ["canonical_compound_crs"],
    })
    return {
        "description": f"{county['state']}-{county['name']} ground DTM; EPSG:2966 + NAVD88/GEOID18 evidence-gated",
        "pipeline": stages,
    }


def pipeline_dsm(county: dict[str, Any], projects: list[dict[str, Any]]) -> dict[str, Any]:
    fips, name = county["fips"], county["name"].lower().replace(" ", "_")
    stages, source_tag = source_stages(county, projects)
    stages.extend(processing_stages(source_tag, FIRST_RETURN))
    stages.append({
        "type": "writers.gdal",
        "filename": f"data/dem/{name}_{fips}_dsm_1m.tif",
        "gdaldriver": "GTiff",
        "resolution": 3.280833333333333,
        "output_type": "max",
        "radius": 6.561666666666666,
        "nodata": -9999.0,
        "data_type": "float32",
        "inputs": ["canonical_compound_crs"],
    })
    return {
        "description": f"{county['state']}-{county['name']} first-return DSM; EPSG:2966 + NAVD88/GEOID18 evidence-gated",
        "pipeline": stages,
    }


def pipeline_buildings(county: dict[str, Any], projects: list[dict[str, Any]]) -> dict[str, Any]:
    fips, name = county["fips"], county["name"].lower().replace(" ", "_")
    stages, source_tag = source_stages(county, projects)
    stages.extend(processing_stages(source_tag, BUILDING_ONLY))
    stages.append({
        "type": "writers.las",
        "filename": f"data/lidar/{name}_{fips}_buildings.laz",
        "compression": True,
        "a_srs": TARGET_COMPOUND_CRS,
        "inputs": ["canonical_compound_crs"],
    })
    return {
        "description": f"{county['state']}-{county['name']} ASPRS class 6 buildings; EPSG:2966 + NAVD88/GEOID18 evidence-gated",
        "pipeline": stages,
    }


def write_json_atomic(destination: Path, value: dict[str, Any]) -> None:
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
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, destination)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=REPOSITORY_ROOT / "data/counties/tri_state_counties.json")
    parser.add_argument("--out-dir", type=Path, default=REPOSITORY_ROOT / "scripts/geospatial/counties")
    parser.add_argument("--fips", action="append")
    args = parser.parse_args(argv)

    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"fail-closed: cannot read county manifest: {exc}", file=sys.stderr)
        return 2

    if manifest.get("canonical_horizontal_crs") != CANONICAL_HORIZONTAL_CRS:
        print("fail-closed: canonical horizontal CRS is not EPSG:2966", file=sys.stderr)
        return 2
    if manifest.get("canonical_vertical_datum") != "NAVD88" or manifest.get("geoid_model") != "GEOID18":
        print("fail-closed: canonical vertical reference must be NAVD88/GEOID18", file=sys.stderr)
        return 2

    written = 0
    skipped = 0
    builders: tuple[tuple[str, Callable[[dict[str, Any], list[dict[str, Any]]], dict[str, Any]]], ...] = (
        ("ground", pipeline_ground),
        ("dsm", pipeline_dsm),
        ("buildings", pipeline_buildings),
    )

    for county in manifest.get("counties", []):
        fips = county.get("fips")
        if args.fips and fips not in args.fips:
            continue
        projects = county.get("ept_projects") or []
        if (
            county.get("runnable") is not True
            or not projects
            or not all(isinstance(project, dict) and is_geodetically_runnable(project) for project in projects)
        ):
            print(f"QUARANTINE {fips}: source CRS, NAVD88/GEOID18 reference, or evidence digest unverified", file=sys.stderr)
            skipped += 1
            continue
        try:
            for kind, builder in builders:
                destination = args.out_dir / f"pdal_{fips}_{kind}.json"
                write_json_atomic(destination, builder(county, projects))
                written += 1
                print(destination)
        except (KeyError, TypeError, ValueError, OSError) as exc:
            print(f"fail-closed {fips}: {exc}", file=sys.stderr)
            return 2

    print(f"wrote {written}; quarantined {skipped}")
    if written == 0:
        print("fail-closed: no geodetically verified EPT projects are eligible for processing", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
