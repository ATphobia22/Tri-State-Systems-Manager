from __future__ import annotations
import json, re
from pathlib import Path
from geodetic_etl.metadata_gate import is_geodetically_runnable
ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "data" / "counties" / "tri_state_counties.json"
SITE_CONSTANTS = ROOT / "backend" / "gov" / "site_constants.py"
FORBIDDEN_BFE = 375.0

def test_manifest_crs_locked():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert data["canonical_horizontal_crs"] == "EPSG:2966"
    assert data["canonical_vertical_datum"] == "NAVD88"
    assert data["ceii_excluded"] is True

def test_ky_il_counties_present():
    fips = {c["fips"] for c in json.loads(MANIFEST.read_text(encoding="utf-8"))["counties"]}
    for r in ("18129", "21225", "21101", "17059", "17193", "17185"):
        assert r in fips

def test_verified_ept_or_explicit_unavailable():
    for county in json.loads(MANIFEST.read_text(encoding="utf-8"))["counties"]:
        projects = county.get("ept_projects") or []
        if not projects:
            assert county.get("runnable") is False or "UNAVAILABLE" in (county.get("notes") or "")
            continue
        verified = all(is_geodetically_runnable(project) for project in projects)
        assert county.get("runnable") is verified
        if not verified:
            assert "unverified" in (county.get("notes") or "").lower()

def test_posey_and_wabash_live_named():
    by = {c["fips"]: c for c in json.loads(MANIFEST.read_text(encoding="utf-8"))["counties"]}
    assert "Posey" in by["18129"]["ept_projects"][0]["name"]
    assert "Wabash" in by["17185"]["ept_projects"][0]["name"]

def test_site_constants_bfe_not_legacy():
    text = SITE_CONSTANTS.read_text(encoding="utf-8")
    for m in re.findall(r"BFE[^\n]*=\s*([0-9.]+)", text):
        assert float(m) != FORBIDDEN_BFE

def test_pdal_pipelines_have_bounds_and_reproject():
    for name in ("pdal_3dep_preview.json", "pdal_3dep_clip.json", "pdal_3dep_dsm.json", "pdal_3dep_buildings.json"):
        pipe = json.loads((ROOT / "scripts" / "geospatial" / name).read_text(encoding="utf-8"))
        ept = next(s for s in pipe["pipeline"] if s.get("type") == "readers.ept")
        assert ept.get("bounds") and ept.get("threads", 0) >= 8
        reprojection = next(s for s in pipe["pipeline"] if s.get("type") == "filters.reprojection")
        assert reprojection["in_srs"] == "EPSG:3857+5703"
        assert reprojection["out_srs"] == "EPSG:2966+5703"






def test_muddi_and_cim_schemas_fail_closed():
    muddi = (ROOT / "schemas" / "muddi_asce38.sql").read_text(encoding="utf-8")
    cim = (ROOT / "schemas" / "iec_cim.sql").read_text(encoding="utf-8")
    assert "geometry(PointZ, 2966)" in muddi
    assert "geometry(LineStringZ, 2966)" in muddi
    assert "vertical_datum TEXT NOT NULL DEFAULT 'UNKNOWN'" in muddi
    assert "AND certification_status = 'CERTIFIED'" in muddi
    assert "AND pe_signed" in muddi
    assert "QL-C and QL-D" in muddi
    assert "geometry(MultiLineString, 2966)" in cim
    assert "ALTER TABLE cim_ceii.feeder FORCE ROW LEVEL SECURITY" in cim
    assert "USING (false)" in cim
    assert "CHECK (scada_read_only)" in cim


def test_existing_database_upgrade_installs_same_fail_closed_gates():
    migration = (ROOT / "schemas" / "004_geodetic_provenance_certification_gate.sql").read_text(encoding="utf-8")
    assert "ADD COLUMN IF NOT EXISTS vertical_datum_verified" in migration
    assert "ADD COLUMN IF NOT EXISTS vertical_transform_operation" in migration
    assert "ADD COLUMN IF NOT EXISTS vertical_grid_sha256" in migration
    assert "DROP CONSTRAINT IF EXISTS dataset_pe_signoff_gate" in migration
    assert "DROP COLUMN IF EXISTS freeboard_m" in migration
    assert "PROVENANCE_LEDGER_LEGACY_EVENTS_REQUIRE_RECONCILIATION" in migration
    assert "PROVENANCE_LEDGER_APPEND_ONLY" in migration


def test_provenance_event_ledger_is_append_only_and_hash_chained():
    schema = (ROOT / "schemas" / "001_tri_state_core.sql").read_text(encoding="utf-8")
    assert "event_sha256 char(64) NOT NULL UNIQUE" in schema
    assert "merkle_root_sha256 char(64) NOT NULL" in schema
    assert "BEFORE UPDATE OR DELETE ON twin.provenance_event" in schema
    assert "BEFORE TRUNCATE ON twin.provenance_event" in schema
    assert "REVOKE UPDATE, DELETE, TRUNCATE ON twin.provenance_event FROM PUBLIC" in schema
    assert "pg_advisory_xact_lock" in schema
    assert "PROVENANCE_LEDGER_PARENT_MISMATCH" in schema


def test_operator_scripts_fail_closed_without_verified_geodetic_inputs():
    lod12 = (ROOT / "auto-3d-city-builder" / "pipeline" / "lod12_from_dem.sh").read_text(encoding="utf-8")
    runner = (ROOT / "auto-3d-city-builder" / "pipeline" / "run_pdal_then_citygml.sh").read_text(encoding="utf-8")
    full = (ROOT / "auto-3d-city-builder" / "pipeline" / "run_full_dem_dsm_buildings.sh").read_text(encoding="utf-8")
    assert "geodetic_etl/verify_ept.py" in lod12
    assert "geodetic_etl/verify_ept.py" in runner
    assert "run_pdal_then_citygml.sh" in full
    assert "|| true" not in lod12 + runner + full
    assert "mount_vernon_lod1_sample.gml" not in lod12 + runner + full


def test_dataset_manifest_schema_cannot_assume_navd88_or_geoid18():
    schema = (ROOT / "schemas" / "001_tri_state_core.sql").read_text(encoding="utf-8")
    assert "vertical_datum text NOT NULL DEFAULT 'UNKNOWN'" in schema
    assert "geoid_model text NOT NULL DEFAULT 'UNKNOWN'" in schema
    assert "vertical_datum_verified boolean NOT NULL DEFAULT false" in schema
    assert "vertical_transform_operation text" in schema
    assert "vertical_grid_sha256 char(64)" in schema
    assert "NGS_INTG_GEOID18" in schema
    assert "horizontal_crs_verified boolean NOT NULL DEFAULT false" in schema
    assert "certification_status text NOT NULL DEFAULT 'UNVERIFIED'" in schema
    assert "DEFAULT 'NAVD88'" not in schema
    assert "DEFAULT 'GEOID18'" not in schema
    assert "certification_status <> 'CERTIFIED'" in schema

if __name__ == "__main__":
    test_manifest_crs_locked(); test_ky_il_counties_present()
    test_verified_ept_or_explicit_unavailable(); test_posey_and_wabash_live_named()
    test_site_constants_bfe_not_legacy(); test_pdal_pipelines_have_bounds_and_reproject()
    print("ALL_GEODETIC_FAIL_CLOSED_PASS")
