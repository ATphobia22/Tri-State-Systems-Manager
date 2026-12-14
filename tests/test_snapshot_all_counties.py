"""Unit tests for the all-9-counties TSM timestamped verified snapshot generator."""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts/geospatial/snapshot_all_counties.py"
SPEC = importlib.util.spec_from_file_location("snapshot_all_counties", MODULE)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


class AllCountiesSnapshotTests(unittest.TestCase):
    def test_all_nine_counties_verified_and_sealed(self):
        manifest = mod.build_all_counties_snapshot(snapshot_version="2026-12-14T16:51:23Z")
        self.assertEqual(manifest["schema_version"], "tsm.tristate-all-counties-snapshot.v1")
        self.assertEqual(manifest["county_count"], 9)
        self.assertEqual(manifest["snapshot_version"], "2026-12-14T16:51:23Z")
        fips_set = {c["fips"] for c in manifest["counties"]}
        self.assertEqual(
            fips_set,
            {"18129", "18163", "18051", "18173", "21225", "21101", "17059", "17193", "17185"},
        )
        for county in manifest["counties"]:
            self.assertRegex(county["boundary_sha256"], r"^[0-9a-f]{64}$")
            self.assertEqual(county["vertical_datum"], "NAVD88")
            self.assertEqual(county["geoid_model"], "GEOID18")
            self.assertFalse(county["survey_grade"])
            self.assertTrue(len(county["ept_projects"]) >= 1)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "snapshot.json"
            digest = mod.write_sealed_snapshot(manifest, out)
            self.assertEqual(digest, mod.sha256_bytes(out.read_bytes()))
            sidecar = out.with_suffix(".json.sha256").read_text(encoding="ascii")
            self.assertEqual(sidecar, f"{digest}  snapshot.json\n")

    def test_missing_boundary_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                mod.build_all_counties_snapshot(boundary_dir=Path(tmp))


if __name__ == "__main__":
    unittest.main()
