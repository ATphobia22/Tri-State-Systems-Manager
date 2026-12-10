import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "geospatial"))

from build_all_counties_twin import run_build


class TestAllCountiesTwinBuild(unittest.TestCase):
    def test_all_nine_counties_present_and_runnable(self) -> None:
        manifest = json.loads((ROOT / "data/counties/tri_state_counties.json").read_text())
        self.assertEqual(manifest["canonical_horizontal_crs"], "EPSG:26916")
        self.assertEqual(manifest["canonical_vertical_datum"], "NAVD88")
        self.assertEqual(manifest["geoid_model"], "GEOID18")
        counties = manifest["counties"]
        self.assertEqual(len(counties), 9)
        fips_set = {c["fips"] for c in counties}
        self.assertEqual(
            fips_set,
            {"18129", "18163", "18051", "18173", "21225", "21101", "17059", "17193", "17185"},
        )
        for c in counties:
            self.assertTrue(c["runnable"], f"{c['name']} must be runnable")
            self.assertTrue(c["ept_projects"], f"{c['name']} must have EPT projects")

    def test_exact_county_boundaries_and_27_pdal_crop_pipelines(self) -> None:
        counties = json.loads((ROOT / "data/counties/tri_state_counties.json").read_text())["counties"]
        for c in counties:
            fips = c["fips"]
            bpath = ROOT / f"data/boundaries/county_{fips}.geojson"
            self.assertTrue(bpath.exists(), f"Missing boundary {bpath}")
            bdoc = json.loads(bpath.read_text())
            self.assertEqual(bdoc["type"], "FeatureCollection")
            self.assertEqual(len(bdoc["features"]), 1)
            self.assertEqual(bdoc["features"][0]["properties"]["GEOID"], fips)

            for kind in ("ground", "dsm", "buildings"):
                p = ROOT / f"scripts/geospatial/counties/pdal_{fips}_{kind}.json"
                self.assertTrue(p.exists(), f"Missing {p}")
                doc = json.loads(p.read_text())
                reproj = [s for s in doc["pipeline"] if s.get("type") == "filters.reprojection"]
                self.assertEqual(len(reproj), 1)
                self.assertTrue(reproj[0]["out_srs"].startswith("EPSG:26916"))
                crops = [s for s in doc["pipeline"] if s.get("type") == "filters.crop"]
                self.assertEqual(len(crops), 1)
                self.assertEqual(crops[0]["polygon"], f"data/boundaries/county_{fips}.geojson")
                self.assertEqual(crops[0]["a_srs"], "EPSG:4326")

    def test_end_to_end_manifests_and_7_layer_terria_catalog(self) -> None:
        build_manifest = json.loads(
            (ROOT / "data/counties/tri_state_county_build_manifest.json").read_text()
        )
        self.assertEqual(build_manifest["county_count"], 9)
        self.assertEqual(build_manifest["layers_per_county"], 7)
        self.assertTrue(build_manifest["all_runnable"])
        for entry in build_manifest["counties"]:
            mpath = ROOT / entry["manifest_path"]
            self.assertTrue(mpath.exists(), f"Missing county manifest {mpath}")
            m = json.loads(mpath.read_text())
            self.assertEqual(m["canonical_epsg"], 26916)
            self.assertEqual(m["vertical_datum"], "NAVD88")
            self.assertEqual(m["geoid_model"], "GEOID18")
            self.assertTrue((ROOT / m["boundary_geojson"]).exists())

        terria = json.loads((ROOT / "data/counties/tri-state-terria-catalog.json").read_text())
        groups = terria["catalog"][0]["members"]
        self.assertEqual(len(groups), 9)
        for g in groups:
            self.assertEqual(len(g["members"]), 7)

    def test_fail_closed_on_mismatched_crs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            bad = json.loads((ROOT / "data/counties/tri_state_counties.json").read_text())
            bad["canonical_horizontal_crs"] = "EPSG:4326"
            bad_path = tmp_path / "bad_counties.json"
            bad_path.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                run_build(
                    bad_path,
                    ROOT / "data/regional/authoritative-exact-county-spatial-requirements-v1.json",
                    tmp_path / "schemas",
                    ROOT / "scripts/geospatial/counties",
                    ROOT / "data/boundaries",
                    tmp_path / "terria.json",
                    tmp_path / "build.json",
                )


if __name__ == "__main__":
    unittest.main()
