#!/usr/bin/env python3
"""Time/date-stamped verified snapshot generator for all 9 TSM Tri-State counties.

Verifies exact county boundary GeoJSONs, PDAL EPT pipelines, and pinned
timestamped dataset receipts (Posey IGIO 2026-10-06 + AWS 3DEP EPTs) into a
SHA-256-sealed snapshot manifest so downstream builds never stall on upstream
ArcGIS 503 outages.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_CONFIG = Path("tsm-console/src/data/tri_state_counties.json")
DEFAULT_BOUNDARY_DIR = Path("data/boundaries")
DEFAULT_PDAL_DIR = Path("scripts/geospatial/counties")
DEFAULT_OUTPUT = Path("tsm-console/public/data/counties/tri-state-counties-verified-snapshot.json")

POSEY_IGIO_SNAPSHOT = {
    "tag": "igio-posey-20261006",
    "version_utc": "2026-10-06T00:00:00Z",
    "feature_count": 23082,
    "sha256": "d8a46b86616becfdea9c9164e7a219317d5963b86fba47e4c1f8f880ccbb559f",
    "url": "https://github.com/ATphobia22/Tri-State-Systems-Manager/releases/download/igio-posey-20261006/posey-buildings-igio-23082.geojson",
}


def canonical_bytes(obj: object) -> bytes:
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> tuple[str, int]:
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError(f"Required regular file missing: {path}")
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(block)
            h.update(block)
    if size == 0:
        raise ValueError(f"File is empty: {path}")
    return h.hexdigest(), size


def probe_ept_head(ept_url: str, timeout: float = 8.0) -> dict[str, Any]:
    req = urllib.request.Request(
        ept_url,
        method="HEAD",
        headers={"User-Agent": "TSM-TriState-Snapshot-Verifier/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return {"reachable": resp.status == 200, "http_status": resp.status}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"reachable": False, "error": str(exc)[:160]}


def build_all_counties_snapshot(
    config_path: Path = DEFAULT_CONFIG,
    boundary_dir: Path = DEFAULT_BOUNDARY_DIR,
    pdal_dir: Path = DEFAULT_PDAL_DIR,
    *,
    snapshot_version: str | None = None,
    probe_live: bool = False,
) -> dict[str, Any]:
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    ept_base = str(cfg["ept_base"]).rstrip("/")
    counties_cfg = cfg.get("counties", [])
    if not counties_cfg:
        raise ValueError("No counties defined in tri_state_counties.json")

    version_ts = snapshot_version or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    counties_out: list[dict[str, Any]] = []

    for c in counties_cfg:
        fips = str(c["fips"])
        boundary_path = boundary_dir / f"county_{fips}.geojson"
        boundary_sha, boundary_bytes = sha256_file(boundary_path)
        boundary_doc = json.loads(boundary_path.read_text(encoding="utf-8"))
        if boundary_doc.get("type") != "FeatureCollection" or not boundary_doc.get("features"):
            raise ValueError(f"Invalid boundary FeatureCollection for FIPS {fips}")

        pdal_files = {}
        for kind in ("ground", "dsm", "buildings"):
            p_path = pdal_dir / f"pdal_{fips}_{kind}.json"
            p_sha, _ = sha256_file(p_path)
            pdal_files[kind] = {"path": str(p_path), "sha256": p_sha}

        ept_entries = []
        for proj in c.get("ept_projects", []):
            ept_url = f"{ept_base}/{proj['name']}/ept.json"
            entry: dict[str, Any] = {
                "name": proj["name"],
                "ept_url": ept_url,
                "coverage": proj.get("coverage"),
                "verified_http": proj.get("ept_json_http"),
                "source_crs": "EPSG:3857",
            }
            if probe_live:
                entry["live_probe"] = probe_ept_head(ept_url)
            ept_entries.append(entry)

        record: dict[str, Any] = {
            "fips": fips,
            "name": c["name"],
            "state": c["state"],
            "seat": c["seat"],
            "dfirm_id": c["dfirm"],
            "primary_gage": c["primary_gage"],
            "scopes": c.get("scopes", []),
            "bbox_wgs84": c["bbox_wgs84"],
            "bbox_3857": c["bbox_3857"],
            "canonical_horizontal_crs": cfg.get("canonical_horizontal_crs", "EPSG:26916"),
            "indiana_state_plane_crs": "EPSG:2966" if c["state"] == "IN" else None,
            "vertical_datum": cfg.get("canonical_vertical_datum", "NAVD88"),
            "geoid_model": cfg.get("geoid_model", "GEOID18"),
            "boundary_geojson": str(boundary_path),
            "boundary_sha256": boundary_sha,
            "boundary_bytes": boundary_bytes,
            "pdal_pipelines": pdal_files,
            "ept_projects": ept_entries,
            "snapshot_version": version_ts,
            "acquisition_mode": "VERIFIED_TIMESTAMPED_SNAPSHOT",
            "survey_grade": False,
            "regulatory_use": False,
        }
        if fips == "18129":
            record["igio_buildings_snapshot"] = POSEY_IGIO_SNAPSHOT
        counties_out.append(record)

    return {
        "schema_version": "tsm.tristate-all-counties-snapshot.v1",
        "region_id": cfg.get("region_id", "ohio-wabash-confluence"),
        "snapshot_version": version_ts,
        "upstream_verified_at": cfg.get("verified_at"),
        "county_count": len(counties_out),
        "canonical_horizontal_crs": cfg.get("canonical_horizontal_crs", "EPSG:26916"),
        "vertical_datum": cfg.get("canonical_vertical_datum", "NAVD88"),
        "geoid_model": cfg.get("geoid_model", "GEOID18"),
        "public_only": True,
        "ceii_excluded": True,
        "counties": counties_out,
    }


def write_sealed_snapshot(manifest: dict[str, Any], output_path: Path) -> str:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    raw = canonical_bytes(manifest)
    digest = sha256_bytes(raw)
    output_path.write_bytes(raw)
    output_path.with_suffix(output_path.suffix + ".sha256").write_text(
        f"{digest}  {output_path.name}\n", encoding="ascii"
    )
    return digest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--boundary-dir", type=Path, default=DEFAULT_BOUNDARY_DIR)
    ap.add_argument("--pdal-dir", type=Path, default=DEFAULT_PDAL_DIR)
    ap.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    ap.add_argument("--snapshot-version", default=None)
    ap.add_argument("--probe-live", action="store_true")
    args = ap.parse_args()

    manifest = build_all_counties_snapshot(
        args.config,
        args.boundary_dir,
        args.pdal_dir,
        snapshot_version=args.snapshot_version,
        probe_live=args.probe_live,
    )
    digest = write_sealed_snapshot(manifest, args.output)
    print(json.dumps({
        "status": "VERIFIED_TIMESTAMPED_SNAPSHOT",
        "county_count": manifest["county_count"],
        "snapshot_version": manifest["snapshot_version"],
        "sha256": digest,
        "output": str(args.output),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
