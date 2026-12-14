import json
import tempfile
import unittest
from pathlib import Path

from provenance_ledger.deterministic_rollback import (
    DeterministicRollbackError,
    DeterministicRollbackManager,
)
from semantic_index.four_tier_loop import FourTierSemanticIndex, SemanticDocument
from tiles_3d.hlod_octree_lod4 import (
    Lod4GmlBuildingSpec,
    build_hlod_tileset_manifest,
    compute_morton_3d,
)


class FourTierAndRollbackTests(unittest.TestCase):
    def test_deterministic_rollback_and_tamper_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cp_path = Path(tmp) / "rollback.jsonl"
            mgr = DeterministicRollbackManager(cp_path)
            c1 = mgr.commit_checkpoint("BASELINE_T0", {"wse_ft": 362.5, "epsg": 2966})
            c2 = mgr.commit_checkpoint("STORM_100YR", {"wse_ft": 374.2, "epsg": 2966})
            self.assertEqual(c2.sequence, 2)

            c3 = mgr.rollback_to_sequence(1)
            self.assertEqual(c3.sequence, 3)
            self.assertEqual(c3.state_payload["wse_ft"], 362.5)
            ok, _ = mgr.verify_chain()
            self.assertTrue(ok)

            # Tamper with line 1 payload on disk and ensure fail-closed rejection
            lines = cp_path.read_text(encoding="utf-8").splitlines()
            tampered = json.loads(lines[0])
            tampered["state_payload"]["wse_ft"] = 999.0
            lines[0] = json.dumps(tampered)
            cp_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

            ok_after, _ = mgr.verify_chain()
            self.assertFalse(ok_after)
            with self.assertRaises(DeterministicRollbackError):
                mgr.rollback_to_sequence(1)

    def test_four_tier_semantic_index_fail_closed_datum_filter(self) -> None:
        idx = FourTierSemanticIndex()
        sha = "b" * 64
        idx.upsert(
            SemanticDocument(
                doc_id="GML_POSEY_01",
                kind="GML_LOD4_STRUCTURE",
                title="Posey County Courthouse LOD4",
                gml_id="GML_POSEY_01",
                h3_res10="8a269a0b48c7fff",
                horizontal_epsg=2966,
                vertical_datum="NAVD88",
                geoid_model="GEOID18",
                provenance_sha256=sha,
                source_path="tiles_3d/hlod_octree_lod4.py",
                tags=("lod4", "posey", "navd88"),
                summary="Extruded LOD4 GML structure",
            )
        )
        idx.upsert(
            SemanticDocument(
                doc_id="BAD_NGVD29",
                kind="DATA_FABRIC_SOURCE",
                title="Unconverted NGVD29 Elevation",
                gml_id=None,
                h3_res10="8a269a0b48c7fff",
                horizontal_epsg=2966,
                vertical_datum="NGVD29",
                geoid_model="GEOID18",
                provenance_sha256=sha,
                source_path="bad.tif",
                tags=("ngvd29",),
                summary="Must be excluded by verified datum gate",
            )
        )
        hits = idx.search("Courthouse", h3_res10="8a269a0b48c7fff", require_verified_datum=True)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].document.doc_id, "GML_POSEY_01")
        self.assertTrue(hits[0].datum_verified)

    def test_hlod_tileset_manifest_and_morton(self) -> None:
        self.assertGreater(compute_morton_3d(0.25, 0.75, 0.5), 0)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "tileset.json"
            manifest = build_hlod_tileset_manifest(
                [
                    Lod4GmlBuildingSpec(
                        gml_id="GML_MV_1",
                        footprint_local_m=[(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)],
                        base_elev_navd88_m=115.0,
                        eave_height_m=4.0,
                        ridge_height_m=6.5,
                        lod_level=4,
                        centroid_ecef_m=(184900.0, -5048000.0, 3901000.0),
                    )
                ],
                out,
                "c" * 64,
            )
            self.assertEqual(manifest["asset"]["version"], "1.1")
            self.assertEqual(len(manifest["root"]["children"]), 1)
            self.assertTrue(out.exists())


if __name__ == "__main__":
    unittest.main()
