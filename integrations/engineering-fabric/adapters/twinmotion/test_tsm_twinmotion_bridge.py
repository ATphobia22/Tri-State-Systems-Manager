# SPDX-License-Identifier: Apache-2.0
"""Unit tests for tsm_twinmotion_bridge."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from tsm_twinmotion_bridge import (
    GeodeticIntegrityError,
    ReceiptIntegrityError,
    US_SURVEY_FOOT_TO_METER,
    build_datasmith_manifest_xml,
    to_unreal_cm_offset,
    verify_adapter_receipt,
)


def _write_receipt_fixture(root: Path, *, overrides: dict | None = None, content: bytes = b"glTF-binary-test") -> Path:
    asset_file = root / "models" / "ohio_wabash_reach.glb"
    asset_file.parent.mkdir(parents=True, exist_ok=True)
    asset_file.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    receipt = {
        "schemaVersion": "TSM-AdapterReceipt-1.0",
        "target": "twinmotion",
        "modelId": "tsm-mount-vernon-reach-01",
        "modelVersion": "1.0.0",
        "geodetic": {
            "horizontalCrs": "EPSG:26916",
            "verticalDatum": "NAVD88",
            "geoidModel": "GEOID18",
            "epoch": "2010.00",
            "units": "meter",
            "originXYZ": [419500.0, 4198000.0, 112.5],
        },
        "assets": [
            {
                "id": "reach_01_mesh",
                "packagePath": "models/ohio_wabash_reach.glb",
                "sha256": digest,
                "anchorXYZ": [419510.0, 4198020.0, 114.0],
            }
        ],
    }
    if overrides:
        receipt.update(overrides)
    receipt_path = root / "receipt.json"
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    return receipt_path


class TwinmotionBridgeTests(unittest.TestCase):
    def test_verify_and_build_datasmith_xml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            receipt_path = _write_receipt_fixture(Path(tmp))
            verified = verify_adapter_receipt(receipt_path)
            self.assertEqual(verified.horizontal_crs, "EPSG:26916")
            self.assertEqual(verified.vertical_datum, "NAVD88")
            self.assertEqual(verified.geoid_model, "GEOID18")
            self.assertEqual(verified.epistemic_status, "PRESENTATION_EVIDENCE")
            self.assertTrue(verified.human_authority_final)
            self.assertEqual(verified.assets[0].translation_cm, (1000.0, -2000.0, 150.0))

            xml_text = build_datasmith_manifest_xml(verified)
            doc = ET.fromstring(xml_text)
            self.assertEqual(doc.tag, "DatasmithUnrealScene")
            props = {el.attrib["name"]: el.attrib["val"] for el in doc.findall(".//KeyValueProperty")}
            self.assertEqual(props["horizontal_crs"], "EPSG:26916")
            self.assertEqual(props["vertical_datum"], "NAVD88")
            self.assertEqual(props["human_authority_final"], "true")
            self.assertEqual(props["epistemic_status"], "PRESENTATION_EVIDENCE")
            self.assertEqual(props["sha256"], verified.assets[0].sha256)

    def test_rejects_sha256_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            receipt_path = _write_receipt_fixture(root)
            (root / "models" / "ohio_wabash_reach.glb").write_bytes(b"tampered")
            with self.assertRaises(ReceiptIntegrityError):
                verify_adapter_receipt(receipt_path)

    def test_rejects_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root.parent / "outside.glb"
            outside.write_bytes(b"escape")
            try:
                receipt_path = _write_receipt_fixture(
                    root,
                    overrides={
                        "assets": [
                            {
                                "id": "escape_asset",
                                "packagePath": "../outside.glb",
                                "sha256": hashlib.sha256(b"escape").hexdigest(),
                            }
                        ]
                    },
                )
                with self.assertRaises(ReceiptIntegrityError):
                    verify_adapter_receipt(receipt_path)
            finally:
                outside.unlink(missing_ok=True)

    def test_rejects_disallowed_crs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            receipt_path = _write_receipt_fixture(
                Path(tmp),
                overrides={
                    "geodetic": {
                        "horizontalCrs": "EPSG:3857",
                        "verticalDatum": "NAVD88",
                        "geoidModel": "GEOID18",
                        "epoch": "2010.00",
                        "units": "meter",
                        "originXYZ": [0.0, 0.0, 0.0],
                    }
                },
            )
            with self.assertRaises(GeodeticIntegrityError):
                verify_adapter_receipt(receipt_path)

    def test_us_survey_foot_conversion(self) -> None:
        origin_m = (1000.0 * US_SURVEY_FOOT_TO_METER, 2000.0 * US_SURVEY_FOOT_TO_METER, 100.0 * US_SURVEY_FOOT_TO_METER)
        tx, ty, tz = to_unreal_cm_offset((1010.0, 2000.0, 100.0), origin_m, "us_survey_foot")
        self.assertAlmostEqual(tx, 10.0 * US_SURVEY_FOOT_TO_METER * 100.0, places=3)
        self.assertEqual(ty, 0.0)
        self.assertEqual(tz, 0.0)


if __name__ == "__main__":
    unittest.main()
