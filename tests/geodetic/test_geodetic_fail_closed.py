from __future__ import annotations
import json, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "data" / "counties" / "tri_state_counties.json"
SITE_CONSTANTS = ROOT / "backend" / "gov" / "site_constants.py"
FORBIDDEN_BFE = 375.0

def test_manifest_crs_locked():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert data["canonical_horizontal_crs"] == "EPSG:26916"
    assert data["canonical_vertical_datum"] == "NAVD88"
    assert data["ceii_excluded"] is True

def test_ky_il_counties_present():
    fips = {c["fips"] for c in json.loads(MANIFEST.read_text(encoding="utf-8"))["counties"]}
    for r in ("18129", "21225", "21101", "17059", "17193", "17185"):
        assert r in fips

def test_verified_ept_or_explicit_unavailable():
    for c in json.loads(MANIFEST.read_text(encoding="utf-8"))["counties"]:
        projects = c.get("ept_projects") or []
        if not projects:
            assert c.get("runnable") is False or "UNAVAILABLE" in (c.get("notes") or "")
            continue
        for p in projects:
            assert p.get("ept_json_http") == 200

def test_posey_and_wabash_live_named():
    by = {c["fips"]: c for c in json.loads(MANIFEST.read_text(encoding="utf-8"))["counties"]}
    assert "Posey" in by["18129"]["ept_projects"][0]["name"]
    assert "Wabash" in by["17185"]["ept_projects"][0]["name"]

def test_site_constants_bfe_not_legacy():
    text = SITE_CONSTANTS.read_text(encoding="utf-8")
    for m in re.findall(r"BFE[^\n]*=\s*([0-9.]+)", text):
        assert float(m) != FORBIDDEN_BFE

def test_pdal_pipelines_have_bounds_and_reproject():
    for name in ("pdal_3dep_clip.json", "pdal_3dep_dsm.json", "pdal_3dep_buildings.json"):
        pipe = json.loads((ROOT / "scripts" / "geospatial" / name).read_text(encoding="utf-8"))
        ept = next(s for s in pipe["pipeline"] if s.get("type") == "readers.ept")
        assert ept.get("bounds") and ept.get("threads", 0) >= 8
        assert next(s for s in pipe["pipeline"] if s.get("type") == "filters.reprojection")["out_srs"] == "EPSG:26916"

if __name__ == "__main__":
    test_manifest_crs_locked(); test_ky_il_counties_present()
    test_verified_ept_or_explicit_unavailable(); test_posey_and_wabash_live_named()
    test_site_constants_bfe_not_legacy(); test_pdal_pipelines_have_bounds_and_reproject()
    print("ALL_GEODETIC_FAIL_CLOSED_PASS")
