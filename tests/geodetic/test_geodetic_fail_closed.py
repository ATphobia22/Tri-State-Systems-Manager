from __future__ import annotations
import json, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "data" / "counties" / "tri_state_counties.json"
SITE_CONSTANTS = ROOT / "backend" / "gov" / "site_constants.py"
CANONICAL_EPSG = 26916
FORBIDDEN_BFE = 375.0

def test_manifest_crs_locked():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert data["canonical_horizontal_crs"] == f"EPSG:{CANONICAL_EPSG}"
    assert data["canonical_vertical_datum"] == "NAVD88"
    assert data["ceii_excluded"] is True
    for c in data["counties"]:
        assert c["state"] in {"IN", "KY", "IL"}
        assert c["ept_projects"]

def test_ky_il_counties_present():
    fips = {c["fips"] for c in json.loads(MANIFEST.read_text(encoding="utf-8"))["counties"]}
    for r in ("18129", "21225", "21101", "17059", "17193", "17185"):
        assert r in fips

def test_site_constants_bfe_not_legacy():
    text = SITE_CONSTANTS.read_text(encoding="utf-8")
    for m in re.findall(r"BFE[^\n]*=\s*([0-9.]+)", text):
        assert float(m) != FORBIDDEN_BFE

def test_pdal_pipelines_have_bounds_and_reproject():
    scripts = ROOT / "scripts" / "geospatial"
    for name in ("pdal_3dep_clip.json", "pdal_3dep_dsm.json", "pdal_3dep_buildings.json"):
        pipe = json.loads((scripts / name).read_text(encoding="utf-8"))
        ept = next(s for s in pipe["pipeline"] if s.get("type") == "readers.ept")
        assert ept.get("bounds") and ept.get("threads", 0) >= 8
        reproj = next(s for s in pipe["pipeline"] if s.get("type") == "filters.reprojection")
        assert reproj["out_srs"] == "EPSG:26916"

if __name__ == "__main__":
    test_manifest_crs_locked(); test_ky_il_counties_present()
    test_site_constants_bfe_not_legacy(); test_pdal_pipelines_have_bounds_and_reproject()
    print("ALL_GEODETIC_FAIL_CLOSED_PASS")
