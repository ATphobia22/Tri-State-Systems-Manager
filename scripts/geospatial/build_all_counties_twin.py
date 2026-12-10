#!/usr/bin/env python3
"""End-to-end Tri-State 9-county Digital Twin manifest, TerriaJS catalog, and provenance builder.

Integrates open-source Digital Twin City standards:
- 3DCityDB v5 (EPSG:26916 / NAVD88)
- CityJSON 2.0 + TSM_ASCE38 extension (QL, height_source, vertical_datum)
- TU Delft roofer LoD2 roof reconstruction from ASPRS class 6 point clouds
- Cesium 3D Tiles 1.1 (glTF 2.0, EXT_structural_metadata, EXT_mesh_features, pg2b3dm outlines)
- TerriaJS federated spatial catalog (7 layers of detail per county)
- OGC SensorThings / USGS OGC streamgage & FEMA NFHL bindings
- Exact US Census TIGER/Line county boundary polygon clipping (no bbox-only selection)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CANONICAL_CRS = "EPSG:26916"
CANONICAL_EPSG = 26916
CANONICAL_VERTICAL_DATUM = "NAVD88"
CANONICAL_GEOID = "GEOID18"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def slug_county(county: dict[str, Any]) -> str:
    state = county["state"].lower()
    name = county["name"].lower().replace(" ", "-")
    return f"{state}-{name}-{county['fips']}"


def build_county_manifest(
    county: dict[str, Any],
    req_by_fips: dict[str, dict[str, Any]],
    boundary_path: Path,
) -> dict[str, Any]:
    fips = county["fips"]
    slug = county["name"].lower().replace(" ", "_")
    city_id = slug_county(county)
    ept_primary = county["ept_projects"][0]["name"]
    req = req_by_fips.get(fips, {})
    return {
        "city_id": city_id,
        "display_name": f"{county['seat']}, {county['name']} County, {county['state']}",
        "fips": fips,
        "state": county["state"],
        "seat": county["seat"],
        "scopes": county.get("scopes", []),
        "bbox_wgs84": county["bbox_wgs84"],
        "bbox_3857": county["bbox_3857"],
        "canonical_epsg": CANONICAL_EPSG,
        "vertical_datum": CANONICAL_VERTICAL_DATUM,
        "geoid_model": CANONICAL_GEOID,
        "ceii_excluded": True,
        "public_only": True,
        "dfirm_id": county.get("dfirm") or req.get("dfirm"),
        "primary_gage": county.get("primary_gage"),
        "boundary_geojson": str(boundary_path),
        "boundary_sha256": sha256_file(boundary_path),
        "inputs": {
            "ept": ept_primary,
            "ept_candidates": [p["name"] for p in county.get("ept_projects", [])],
            "boundary_polygon": str(boundary_path),
            "pdal_ground": f"scripts/geospatial/counties/pdal_{fips}_ground.json",
            "pdal_dsm": f"scripts/geospatial/counties/pdal_{fips}_dsm.json",
            "pdal_buildings": f"scripts/geospatial/counties/pdal_{fips}_buildings.json",
            "dem_path": f"data/dem/{slug}_{fips}_ground_1m.tif",
            "dsm_path": f"data/dem/{slug}_{fips}_dsm_1m.tif",
            "buildings_laz": f"data/lidar/{slug}_{fips}_buildings.laz",
            "footprints_path": f"data/footprints/{slug}_{fips}_buildings_26916.geojson",
            "citygml_path": f"data/citygml/{slug}_{fips}_lod2.gml",
            "cityjson_path": f"data/cityjson/{slug}_{fips}_lod2.city.json",
        },
        "lod_policy": {
            "buildings": "LoD2 via TU Delft roofer (fallback LoD1 extrusion with measuredHeight); CityJSON 2.0 + TSM_ASCE38",
            "terrain": "1m 3DEP ground class 2 via PDAL EPT + NAVD88/GEOID18 + exact county polygon crop",
            "roads": "Census TIGER/Line 2026 + OpenDRIVE via rtron when available",
        },
        "standards": {
            "citydb": "3DCityDB v5.1.4 (SRID 26916)",
            "cityjson_extension": "auto-3d-city-builder/schemas/tsm-asce38.ext.json",
            "tiles_3d": "3D Tiles 1.1 (glTF 2.0 + EXT_structural_metadata + EXT_mesh_features + CESIUM_primitive_outline)",
            "sensor_api": "OGC SensorThings / USGS OGC latest-continuous",
        },
        "tileset_root": f"tiles/{city_id}/tileset.json",
        "deploy": f"bash auto-3d-city-builder/pipeline/generate_city_stack.sh auto-3d-city-builder/schemas/{city_id}_manifest.json",
    }


def build_terria_catalog(counties: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a TerriaJS-compatible federated 3D/2D county catalog with 7 layers per county."""
    groups = []
    for c in counties:
        fips = c["fips"]
        cid = slug_county(c)
        slug = c["name"].lower().replace(" ", "_")
        w, s, e, n = c["bbox_wgs84"]
        rect = {"west": w, "south": s, "east": e, "north": n}
        groups.append(
            {
                "id": f"tsm-county-{fips}",
                "name": f"{c['name']} County, {c['state']} ({fips})",
                "type": "group",
                "members": [
                    {
                        "id": f"tsm-3dtiles-{fips}",
                        "name": f"{c['name']} LoD2 3D Buildings (3D Tiles 1.1 + TSM_ASCE38)",
                        "type": "3d-tiles",
                        "url": f"tiles/{cid}/tileset.json",
                        "rectangle": rect,
                    },
                    {
                        "id": f"tsm-dtm-{fips}",
                        "name": f"{c['name']} 1m Bare-Earth Terrain DTM (NAVD88 GEOID18)",
                        "type": "cesium-terrain",
                        "url": f"tiles/{cid}/terrain/layer.json",
                        "rectangle": rect,
                    },
                    {
                        "id": f"tsm-dsm-{fips}",
                        "name": f"{c['name']} 1m Surface & Canopy DSM",
                        "type": "cog",
                        "url": f"data/dem/{slug}_{fips}_dsm_1m.tif",
                        "rectangle": rect,
                    },
                    {
                        "id": f"tsm-nfhl-{fips}",
                        "name": f"{c['name']} FEMA NFHL Flood Hazard Zones & BFEs (DFIRM {c.get('dfirm', '')})",
                        "type": "esri-mapServer",
                        "url": "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer",
                        "layers": "28,16,14",
                        "rectangle": rect,
                    },
                    {
                        "id": f"tsm-boundary-{fips}",
                        "name": f"{c['name']} Exact Census TIGER/Line Boundary ({fips})",
                        "type": "geojson",
                        "url": f"data/boundaries/county_{fips}.geojson",
                        "rectangle": rect,
                    },
                    {
                        "id": f"tsm-usgs-gage-{fips}",
                        "name": f"{c['name']} Primary Streamgage ({c.get('primary_gage', 'USGS')})",
                        "type": "geojson",
                        "url": f"data/gages/{c.get('primary_gage', fips)}.geojson",
                        "rectangle": rect,
                    },
                    {
                        "id": f"tsm-h3-journal-{fips}",
                        "name": f"{c['name']} H3 Environmental & Freeboard Index (Res 7-10)",
                        "type": "geojson",
                        "url": f"api/v1/environmental-journal/county/{fips}",
                        "rectangle": rect,
                    },
                ],
            }
        )
    return {
        "homeCamera": {"west": -88.4, "south": 37.5, "east": -87.0, "north": 38.6},
        "catalog": [
            {
                "id": "tsm-tri-state-root",
                "name": "Tri-State Systems Manager — 9-County Digital Twin",
                "type": "group",
                "isOpen": True,
                "members": groups,
            }
        ],
    }


def run_build(
    counties_path: Path,
    req_path: Path,
    schemas_dir: Path,
    pdal_dir: Path,
    boundary_dir: Path,
    terria_out: Path,
    build_manifest_out: Path,
) -> dict[str, Any]:
    manifest = json.loads(counties_path.read_text(encoding="utf-8"))
    if manifest.get("canonical_horizontal_crs") != CANONICAL_CRS:
        raise ValueError(f"Fail-closed CRS mismatch: expected {CANONICAL_CRS}")
    if manifest.get("canonical_vertical_datum") != CANONICAL_VERTICAL_DATUM:
        raise ValueError(f"Fail-closed vertical datum mismatch: expected {CANONICAL_VERTICAL_DATUM}")

    req_data = json.loads(req_path.read_text(encoding="utf-8"))
    req_by_fips = {c["fips"]: c for c in req_data.get("counties", [])}

    schemas_dir.mkdir(parents=True, exist_ok=True)
    counties_summary = []

    for county in manifest["counties"]:
        fips = county["fips"]
        if not county.get("runnable", False):
            raise ValueError(f"Fail-closed: county {fips} ({county['name']}) is not runnable")

        boundary_path = boundary_dir / f"county_{fips}.geojson"
        if not boundary_path.exists():
            raise FileNotFoundError(f"Missing exact county boundary GeoJSON: {boundary_path}")

        pdal_hashes = {}
        for kind in ("ground", "dsm", "buildings"):
            pfile = pdal_dir / f"pdal_{fips}_{kind}.json"
            if not pfile.exists():
                raise FileNotFoundError(f"Missing PDAL pipeline: {pfile}")
            pdal_hashes[kind] = sha256_file(pfile)

        c_manifest = build_county_manifest(county, req_by_fips, boundary_path)
        mfile = schemas_dir / f"{c_manifest['city_id']}_manifest.json"
        mfile.write_text(json.dumps(c_manifest, indent=2) + "\n", encoding="utf-8")

        counties_summary.append(
            {
                "fips": fips,
                "name": county["name"],
                "state": county["state"],
                "city_id": c_manifest["city_id"],
                "boundary_geojson": str(boundary_path),
                "boundary_sha256": c_manifest["boundary_sha256"],
                "manifest_path": str(mfile),
                "manifest_sha256": sha256_file(mfile),
                "pdal_sha256": pdal_hashes,
                "ept_primary": county["ept_projects"][0]["name"],
                "scopes": county.get("scopes", []),
            }
        )

    terria_catalog = build_terria_catalog(manifest["counties"])
    terria_out.write_text(json.dumps(terria_catalog, indent=2) + "\n", encoding="utf-8")

    build_report = {
        "schema": "tsm-tri-state-county-build-manifest-v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "canonical_horizontal_crs": CANONICAL_CRS,
        "canonical_vertical_datum": CANONICAL_VERTICAL_DATUM,
        "geoid_model": CANONICAL_GEOID,
        "county_count": len(counties_summary),
        "layers_per_county": 7,
        "all_runnable": True,
        "terria_catalog_path": str(terria_out),
        "terria_catalog_sha256": sha256_file(terria_out),
        "counties": counties_summary,
    }
    build_manifest_out.write_text(json.dumps(build_report, indent=2) + "\n", encoding="utf-8")
    return build_report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--counties", type=Path, default=Path("data/counties/tri_state_counties.json"))
    ap.add_argument("--requirements", type=Path, default=Path("data/regional/authoritative-exact-county-spatial-requirements-v1.json"))
    ap.add_argument("--schemas-dir", type=Path, default=Path("auto-3d-city-builder/schemas"))
    ap.add_argument("--pdal-dir", type=Path, default=Path("scripts/geospatial/counties"))
    ap.add_argument("--boundary-dir", type=Path, default=Path("data/boundaries"))
    ap.add_argument("--terria-out", type=Path, default=Path("data/counties/tri-state-terria-catalog.json"))
    ap.add_argument("--build-manifest-out", type=Path, default=Path("data/counties/tri_state_county_build_manifest.json"))
    args = ap.parse_args()

    try:
        report = run_build(
            args.counties,
            args.requirements,
            args.schemas_dir,
            args.pdal_dir,
            args.boundary_dir,
            args.terria_out,
            args.build_manifest_out,
        )
    except Exception as exc:
        print(f"FAIL-CLOSED: {exc}", file=sys.stderr)
        return 1

    print(f"BUILT {report['county_count']} COUNTIES ({report['layers_per_county']} layers each, {report['canonical_horizontal_crs']} / {report['canonical_vertical_datum']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
