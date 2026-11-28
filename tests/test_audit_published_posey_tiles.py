"""Deterministic fixtures for the published Posey 3D Tiles structural audit."""
import hashlib
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "geospatial"))
from audit_published_posey_tiles import AuditError, audit, main  # noqa: E402


def glb(ids, feature_count=None):
    raw = struct.pack("<" + "I" * len(ids), *ids)
    doc = {
        "asset": {"version": "2.0"},
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(raw)}],
        "buffers": [{"byteLength": len(raw)}],
        "extensionsUsed": ["EXT_mesh_features", "EXT_structural_metadata"],
        "extensions": {"EXT_structural_metadata": {
            "schema": {"id": "tsm", "classes": {"building": {"properties": {"OBJECTID": {"type": "SCALAR", "componentType": "UINT32"}}}}},
            "propertyTables": [{"class": "building", "count": len(ids), "properties": {"OBJECTID": {"values": 0}}}],
        }},
        "meshes": [{"primitives": [{"extensions": {"EXT_mesh_features": {"featureIds": [{
            "featureCount": len(ids) if feature_count is None else feature_count,
            "propertyTable": 0,
        }]}}}]}],
    }
    j = json.dumps(doc, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    raw += b"\0" * (-len(raw) % 4)
    total = 12 + 8 + len(j) + 8 + len(raw)
    return (
        struct.pack("<III", 0x46546C67, 2, total)
        + struct.pack("<I4s", len(j), b"JSON") + j
        + struct.pack("<I4s", len(raw), b"BIN\0") + raw
    )


def build_fixture(root: Path, source_ids=(1, 2), screening_ids=(1, 2), mesh_tiles=((1, 2),)):
    source = root / "source"
    pages = source / "raw-pages"
    pages.mkdir(parents=True)
    inventory = {
        "source_identity_complete": True,
        "source_objectid_field": "objectid",
        "official_feature_count": len(source_ids),
        "official_sorted_objectids_sha256": hashlib.sha256(
            (json.dumps(sorted(source_ids), separators=(",", ":")) + "\n").encode()
        ).hexdigest(),
        "source_crs_wkid": 3857,
        "source_has_z": False,
        "survey_grade": False,
        "heights_complete": False,
        "dem_coverage_verified": False,
    }
    inventory_path = source / "posey-source-inventory.json"
    inventory_path.write_text(json.dumps(inventory))
    (pages / "page.json").write_text(json.dumps({
        "features": [{"attributes": {"OBJECTID": oid}} for oid in source_ids]
    }))

    published = root / "published" / "3d-tiles"
    building = published / "buildings-lidar-12450"
    content = building / "content" / "2" / "0"
    content.mkdir(parents=True)
    checksum_files = {}
    for i, ids in enumerate(mesh_tiles):
        name = f"{i}.glb"
        blob = glb(ids)
        (content / name).write_bytes(blob)
        checksum_files[f"content/2/0/{name}"] = blob
    (building / "subtrees" / "2" / "0").mkdir(parents=True)
    subtree = b"{}"
    (building / "subtrees" / "2" / "0" / "0.subtree").write_bytes(subtree)
    (building / "subtrees" / "2" / "0" / "0.bin").write_bytes(b"\0")
    nested = {
        "asset": {"version": "1.1", "extras": {"tsm": {"authorityClass": "DERIVED"}}},
        "root": {
            "content": {"uri": "content/{level}/{x}/{y}.glb"},
            "implicitTiling": {"subdivisionScheme": "QUADTREE", "subtreeLevels": 2, "availableLevels": 3},
        },
    }
    nested_bytes = json.dumps(nested).encode()
    (building / "tileset.json").write_bytes(nested_bytes)
    checksum_files["tileset.json"] = nested_bytes
    checksum_files["subtrees/2/0/0.subtree"] = subtree
    checksum_files["subtrees/2/0/0.bin"] = b"\0"
    lines = [
        f"{hashlib.sha256(data).hexdigest()}  {name}"
        for name, data in sorted(checksum_files.items())
    ]
    (building / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    root_tileset = {
        "asset": {"version": "1.1"},
        "root": {"content": {"uri": "buildings-lidar-12450/tileset.json"}},
    }
    root_path = published / "tileset.json"
    root_path.write_text(json.dumps(root_tileset))
    screening_path = published / "buildings-3d.json"
    screening_path.write_text(json.dumps({
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "properties": {"sourceObjectId": oid}, "geometry": None}
            for oid in screening_ids
        ],
    }))
    return inventory_path, pages, screening_path, root_path, building


class PublishedPoseyTileAuditTests(unittest.TestCase):
    def test_complete_fixture_passes_structural_id_and_checksum_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = build_fixture(Path(tmp))
            result = audit(*args[:4])
            self.assertTrue(result["coverage_complete"])
            self.assertEqual(result["source"]["official_feature_count"], 2)
            self.assertEqual(result["mesh"]["unique_objectid_count"], 2)
            self.assertEqual(result["tiles"]["checksum_failures"], [])
            self.assertFalse(result["engineering_use"])

    def test_partial_mesh_coverage_is_reported_not_promoted(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = build_fixture(Path(tmp), source_ids=(1, 2, 3), screening_ids=(1, 2, 3), mesh_tiles=((1, 2),))
            result = audit(*args[:4])
            self.assertFalse(result["coverage_complete"])
            self.assertEqual(result["mesh"]["source_ids_missing_from_mesh"], 1)
            self.assertEqual(result["mesh"]["mesh_ids_not_in_source"], 0)

    def test_mesh_id_outside_authoritative_source_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = build_fixture(Path(tmp), source_ids=(1, 2), screening_ids=(1, 2), mesh_tiles=((1, 3),))
            result = audit(*args[:4])
            self.assertFalse(result["coverage_complete"])
            self.assertEqual(result["mesh"]["mesh_ids_not_in_source"], 1)

    def test_duplicate_mesh_ids_across_tiles_are_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = build_fixture(Path(tmp), source_ids=(1, 2), screening_ids=(1, 2), mesh_tiles=((1,), (1, 2)))
            result = audit(*args[:4])
            self.assertFalse(result["coverage_complete"])
            self.assertEqual(result["mesh"]["duplicate_objectid_count"], 1)

    def test_checksum_mismatch_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = build_fixture(Path(tmp))
            checksum = args[4] / "SHA256SUMS"
            checksum.write_text(checksum.read_text().replace("content/2/0/0.glb", "content/2/0/missing.glb"))
            result = audit(*args[:4])
            self.assertFalse(result["coverage_complete"])
            self.assertTrue(result["tiles"]["checksum_failures"])

    def test_unmanifested_tile_file_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = build_fixture(Path(tmp))
            extra = args[4] / "content" / "2" / "0" / "extra.glb"
            extra.write_bytes(glb((3,)))
            result = audit(*args[:4])
            self.assertFalse(result["coverage_complete"])
            self.assertTrue(any("unmanifested file" in x for x in result["tiles"]["checksum_failures"]))
            self.assertEqual(result["tiles"]["checksum_manifest_verified"], result["tiles"]["checksum_manifest_entries"])

    def test_screening_id_outside_source_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = build_fixture(Path(tmp), source_ids=(1, 2), screening_ids=(1, 2, 3), mesh_tiles=((1, 2),))
            result = audit(*args[:4])
            self.assertFalse(result["coverage_complete"])
            self.assertEqual(result["screening"]["extra_ids_not_in_source"], 1)

    def test_glb_mesh_feature_count_must_match_property_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = build_fixture(Path(tmp))
            glb_path = args[4] / "content" / "2" / "0" / "0.glb"
            glb_path.write_bytes(glb((1, 2), feature_count=1))
            with self.assertRaises(AuditError):
                audit(*args[:4])

    def test_source_digest_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = build_fixture(Path(tmp))
            inv = json.loads(args[0].read_text())
            inv["official_sorted_objectids_sha256"] = "0" * 64
            args[0].write_text(json.dumps(inv))
            with self.assertRaises(AuditError):
                audit(*args[:4])

    def test_missing_nested_tileset_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = build_fixture(Path(tmp))
            args[4].joinpath("tileset.json").unlink()
            with self.assertRaises(AuditError):
                audit(*args[:4])

    def test_cli_writes_partial_receipt_and_returns_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = build_fixture(Path(tmp), source_ids=(1, 2, 3), screening_ids=(1, 2, 3), mesh_tiles=((1, 2),))
            out = Path(tmp) / "audit.json"
            old = sys.argv
            try:
                sys.argv = [
                    "audit", "--source-inventory", str(args[0]),
                    "--source-pages-dir", str(args[1]), "--screening-geojson", str(args[2]),
                    "--root-tileset", str(args[3]), "--output", str(out),
                ]
                self.assertEqual(main(), 2)
                self.assertTrue(out.is_file())
                self.assertFalse(json.loads(out.read_text())["coverage_complete"])
            finally:
                sys.argv = old


if __name__ == "__main__":
    unittest.main()
