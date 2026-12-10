"""Unit tests for the fail-closed CityDB 3D Tiles validator."""
from __future__ import annotations

import json
import struct
import tempfile
import unittest
from pathlib import Path

from validate_citydb_3dtiles import (
    ValidationError,
    parse_glb,
    validate_input_receipt,
    validate_tileset,
    write_provenance_manifest,
)


def valid_receipt() -> dict:
    digest = "a" * 64
    return {
        "schema_version": "1.0.0",
        "dataset_id": "test-citydb-import",
        "canonical_epsg": 26916,
        "source_horizontal_crs": "EPSG:26916",
        "horizontal_transform_operation": "IDENTITY_EPSG_26916",
        "horizontal_transform_evidence_sha256": digest,
        "vertical_datum": "NAVD88",
        "vertical_datum_verified": True,
        "source_vertical_datum": "ELLIPSOID_WGS84",
        "vertical_operation": {
            "method": "GEOID18",
            "operation_name": "NOAA GEOID18 geoid-height conversion",
            "evidence_uri": "https://geodesy.noaa.gov/GEOID/",
            "evidence_sha256": digest,
            "grid_name": "GEOID18",
            "grid_sha256": digest,
        },
        "source_manifest_uri": "https://example.invalid/source-manifest.json",
        "official_sorted_objectids_sha256": digest,
        "source_manifest_sha256": digest,
        "database_import_receipt_uri": "https://example.invalid/import-receipt.json",
        "database_import_sha256": digest,
        "database_feature_count": 1,
        "verified_by": "test reviewer",
        "reviewer_role": "geospatial quality reviewer",
        "reviewed_at": "2026-12-10T12:00:00Z",
    }


def write_test_glb(path: Path, include_metadata: bool = True) -> None:
    document = {
        "asset": {"version": "2.0", "generator": "TSM validator unit fixture"},
        "extensionsUsed": ["EXT_structural_metadata"] if include_metadata else [],
        "extensions": {
            "EXT_structural_metadata": {
                "schema": {"id": "TSM_TEST", "classes": {"Building": {"properties": {"objectid": {"type": "STRING"}}}}},
                "propertyTables": [
                    {"class": "Building", "count": 1, "properties": {"objectid": {"values": 0}}}
                ],
            }
        } if include_metadata else {},
    }
    encoded = json.dumps(document, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    total_length = 12 + 8 + len(encoded)
    path.write_bytes(
        struct.pack("<4sII", b"glTF", 2, total_length)
        + struct.pack("<I4s", len(encoded), b"JSON")
        + encoded
    )


class CityDbTilesValidatorTests(unittest.TestCase):
    def test_verified_geodetic_receipt_is_accepted(self) -> None:
        self.assertEqual(validate_input_receipt(valid_receipt())["canonical_epsg"], 26916)

    def test_unverified_vertical_datum_is_rejected(self) -> None:
        receipt = valid_receipt()
        receipt["vertical_datum_verified"] = False
        with self.assertRaisesRegex(ValidationError, "explicitly verified as NAVD88"):
            validate_input_receipt(receipt)

    def test_wrong_geoid_operation_source_datum_is_rejected(self) -> None:
        receipt = valid_receipt()
        receipt["source_vertical_datum"] = "NAVD88"
        with self.assertRaisesRegex(ValidationError, "GEOID18 conversion requires"):
            validate_input_receipt(receipt)

    def test_unknown_receipt_fields_are_rejected(self) -> None:
        receipt = valid_receipt()
        receipt["unreviewed_override"] = True
        with self.assertRaisesRegex(ValidationError, "unsupported fields"):
            validate_input_receipt(receipt)

    def test_missing_import_hash_is_rejected(self) -> None:
        receipt = valid_receipt()
        receipt["database_import_sha256"] = "invalid"
        with self.assertRaisesRegex(ValidationError, "database_import_sha256"):
            validate_input_receipt(receipt)

    def test_glb_without_structural_metadata_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tile.glb"
            write_test_glb(path, include_metadata=False)
            with self.assertRaisesRegex(ValidationError, "not declared in extensionsUsed"):
                parse_glb(path)

    def test_tileset_requires_version_1_1_and_metadata_bearing_glb(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tileset = {
                "asset": {"version": "1.1"},
                "geometricError": 10.0,
                "root": {
                    "boundingVolume": {"box": [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]},
                    "geometricError": 10.0,
                    "content": {"uri": "tile.glb"},
                },
            }
            (root / "tileset.json").write_text(json.dumps(tileset), encoding="utf-8")
            write_test_glb(root / "tile.glb")
            parsed, glbs = validate_tileset(root / "tileset.json")
            self.assertEqual(parsed["asset"]["version"], "1.1")
            self.assertEqual(len(glbs), 1)

    def test_tileset_version_1_0_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "tileset.json").write_text(json.dumps({
                "asset": {"version": "1.0"},
                "geometricError": 0.0,
                "root": {"boundingVolume": {}},
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValidationError, "exactly 1.1"):
                validate_tileset(root / "tileset.json")

    def test_provenance_manifest_is_derived_and_non_certifying(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tileset_path = root / "tileset.json"
            tileset_path.write_text(json.dumps({
                "asset": {"version": "1.1"},
                "geometricError": 10.0,
                "root": {"boundingVolume": {"box": [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]}},
            }), encoding="utf-8")
            glb = root / "tile.glb"
            write_test_glb(glb)
            receipt_path = root / "receipt.json"
            receipt_path.write_text(json.dumps(valid_receipt()), encoding="utf-8")
            manifest = write_provenance_manifest(
                root, tileset_path, receipt_path, valid_receipt(), [glb],
                "ghcr.io/3dcitydb/citydb-3dtiler:1.0.0",
            )
            self.assertEqual(manifest["authority_class"], "DERIVED")
            self.assertFalse(manifest["engineering_use"])
            self.assertFalse(manifest["regulatory_use"])
            self.assertTrue((root / "SHA256SUMS").is_file())
            self.assertTrue((root / "tsm-tileset-manifest.json").is_file())


if __name__ == "__main__":
    unittest.main()
