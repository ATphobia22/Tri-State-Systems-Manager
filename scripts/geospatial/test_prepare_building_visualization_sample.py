import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path

from scripts.geospatial import prepare_building_visualization_sample as sample


def feature(sid, provenance="OBSERVED", status="OK"):
    return {
        "type": "Feature",
        "properties": {
            "igioObjectId": sid,
            "lidarHeightStatus": status,
            "heightProvenance": provenance,
            "lidarHeightFt": 24.5,
            "lidarHeightUncertaintyM": 0.25,
            "lidarHeightConfidence": "HIGH",
            "lidarHeightDatum": "NAVD88",
            "lidarHeightUnit": "ftUS",
            "lidarGroundElevM": 101.25,
            "lidarSource": (
                "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/fixture/ept.json"
                if provenance == "OBSERVED"
                else "https://giselevationingov.s3.amazonaws.com/copc/statewide/2020/SPW/ql2/IN2020_26850945_12.copc.laz"
            ),
            "heightProvenanceMethod": (
                "3DEP EPT Class 6 building points"
                if provenance == "OBSERVED"
                else "Indiana 2020 COPC elevated Class 1 returns (footprint-clipped)"
            ),
        },
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[0, 0], [0.001, 0], [0.001, 0.001], [0, 0.001], [0, 0]]],
        },
    }


def write_json(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def minimal_glb():
    document = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": 0}]}
    chunk = json.dumps(document, separators=(",", ":")).encode("utf-8")
    chunk += b" " * ((4 - len(chunk) % 4) % 4)
    json_chunk = struct.pack("<I4s", len(chunk), b"JSON") + chunk
    binary_chunk = struct.pack("<I4s", 0, b"BIN\0")
    return struct.pack("<4sII", b"glTF", 2, 12 + len(json_chunk) + len(binary_chunk)) + json_chunk + binary_chunk


class VisualizationSampleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_selects_sorted_observed_and_derived_only_with_inventory_receipt(self):
        features = [
            feature(9, "OVERTURE"),
            feature(3, "DERIVED"),
            feature(1, "OBSERVED"),
            feature(7, "ESTIMATED_FALLBACK_INFORMATIONAL_ONLY"),
            feature(5, "OBSERVED", "tree-confound-unreliable"),
        ]
        input_path = self.root / "merged.geojson"
        inventory_path = self.root / "inventory.json"
        output_path = self.root / "sample.geojson"
        receipt_path = self.root / "receipt.json"
        ids = [item["properties"]["igioObjectId"] for item in features]
        write_json(input_path, {"type": "FeatureCollection", "features": features})
        write_json(inventory_path, {
            "source_identity_complete": True,
            "official_feature_count": len(features),
            "official_sorted_objectids_sha256": sample.canonical_id_sha256(ids),
        })

        receipt = sample.prepare_sample(
            input_path, inventory_path, output_path, receipt_path,
            expected_inventory_count=len(features), sample_size=2,
        )
        selected = json.loads(output_path.read_text())["features"]
        self.assertEqual([item["properties"]["igioObjectId"] for item in selected], [1, 3])
        self.assertEqual(receipt["sample"]["heightEvidenceCounts"], {"OBSERVED": 1, "DERIVED": 1})
        self.assertEqual(receipt["sample"]["heightRobustSpreadIndicatorSummaryM"]["mean"], 0.25)
        self.assertFalse(receipt["publicationEligible"])
        self.assertFalse(receipt["engineeringUse"])
        self.assertEqual(receipt["sampleEstimatedHeightCount"], 0)
        self.assertEqual(receipt["sampleDefaultOrOvertureHeightCount"], 0)

    def test_rejects_non_authoritative_source_uri_and_method(self):
        item = feature(1, "OBSERVED")
        item["properties"]["lidarSource"] = "https://example.invalid/fabricated-ept.json"
        self.assertEqual(sample.exclusion_reason(item), "observed-source-or-method-not-authoritative")
        item = feature(2, "DERIVED")
        item["properties"]["heightProvenanceMethod"] = "unverified point cloud"
        self.assertEqual(sample.exclusion_reason(item), "derived-source-or-method-not-authoritative")
        item = feature(3, "OBSERVED")
        item["properties"]["lidarHeightUncertaintyM"] = None
        self.assertEqual(sample.exclusion_reason(item), "height-robust-spread-indicator-unavailable")

    def test_rejects_inventory_count_and_sorted_identity_mismatches(self):
        features = [feature(1), feature(2, "DERIVED")]
        input_path = self.root / "merged.json"
        inventory_path = self.root / "inventory.json"
        write_json(input_path, {"features": features})
        write_json(inventory_path, {
            "source_identity_complete": True,
            "official_feature_count": 99,
            "official_sorted_objectids_sha256": sample.canonical_id_sha256([1, 2]),
        })
        with self.assertRaisesRegex(ValueError, "count"):
            sample.prepare_sample(input_path, inventory_path, self.root / "out.json",
                                  self.root / "receipt.json", 2, 1)

        write_json(inventory_path, {
            "source_identity_complete": True,
            "official_feature_count": 2,
            "official_sorted_objectids_sha256": "0" * 64,
        })
        with self.assertRaisesRegex(ValueError, "digest"):
            sample.prepare_sample(input_path, inventory_path, self.root / "out.json",
                                  self.root / "receipt.json", 2, 1)

    def test_never_substitutes_default_overture_or_estimated_heights(self):
        features = [
            feature(1, "DEFAULT"),
            feature(2, "OVERTURE"),
            feature(3, "ESTIMATED_FALLBACK_INFORMATIONAL_ONLY"),
            feature(4, "OBSERVED", "UNAVAILABLE"),
        ]
        input_path = self.root / "merged.json"
        inventory_path = self.root / "inventory.json"
        write_json(input_path, {"features": features})
        ids = [1, 2, 3, 4]
        write_json(inventory_path, {
            "source_identity_complete": True,
            "official_feature_count": 4,
            "official_sorted_objectids_sha256": sample.canonical_id_sha256(ids),
        })
        with self.assertRaisesRegex(ValueError, "no estimated"):
            sample.prepare_sample(input_path, inventory_path, self.root / "out.json",
                                  self.root / "receipt.json", 4, 1)

    def test_seal_marks_tiles_nonpublishable_and_rehashes_every_glb(self):
        tiles_dir = self.root / "tiles"
        tiles_dir.mkdir()
        (tiles_dir / "1.glb").write_bytes(minimal_glb())
        write_json(tiles_dir / "tileset.json", {
            "asset": {
                "version": "1.1",
                "extras": {"tsm": {
                    "authorityClass": "DERIVED",
                    "engineeringUse": False,
                    "regulatoryUse": False,
                    "sourceObjectIdsReconciled": True,
                }},
            },
            "root": {"children": [{
                "content": {"uri": "1.glb"},
                "extras": {"tsm": {
                    "sourceObjectId": 1,
                    "heightProvenance": "OBSERVED",
                    "verticalPlacementStatus": "NAVD88_AS_ELLIPSOID_UNVERIFIED_PREVIEW",
                }},
            }]},
        })
        write_json(tiles_dir / "manifest.json", {
            "content": ["1.glb"],
            "input": {
                "featureCount": 1,
                "tileCount": 1,
                "measuredHeightCount": 1,
                "heightSources": {"OBSERVED": 1, "DERIVED": 0,
                                  "ESTIMATED_FALLBACK_INFORMATIONAL_ONLY": 0},
                "explicitScreeningEstimateCount": 0,
                "screeningFallbackObjectIds": [],
            },
        })
        receipt_path = self.root / "receipt.json"
        write_json(receipt_path, {
            "productClass": sample.PRODUCT_CLASS,
            "sourceInventory": {
                "featureCount": 5,
                "receiptSha256": "a" * 64,
                "officialSortedObjectIdsSha256": "b" * 64,
            },
            "sourceData": {"featureCount": 5, "mergedGeoJsonSha256": "c" * 64},
            "publicationEligible": False,
            "scientificAcceptanceEligible": False,
            "engineeringUse": False,
            "regulatoryUse": False,
            "humanReviewStatus": "NOT_REVIEWED",
            "sampleEstimatedHeightCount": 0,
            "sampleDefaultOrOvertureHeightCount": 0,
            "sample": {
                "featureCount": 1,
                "selectedObjectIds": [1],
                "selectedObjectIdsSha256": sample.canonical_id_sha256([1]),
                "heightEvidenceCounts": {"OBSERVED": 1, "DERIVED": 0},
                "heightEvidenceByObjectId": [{
                    "objectId": 1,
                    "heightProvenance": "OBSERVED",
                    "heightRobustSpreadIndicatorM": 0.25,
                    "heightConfidence": "HIGH",
                }],
                "heightRobustSpreadIndicatorSummaryM": {
                    "min": 0.25, "max": 0.25, "mean": 0.25,
                    "interpretation": "robust point-cloud spread indicator; not survey accuracy or a confidence interval",
                },
                "heightConfidenceCounts": {"HIGH": 1, "MEDIUM": 0, "LOW": 0},
            },
        })

        result = sample.seal_visualization_tiles(tiles_dir, receipt_path)
        tileset = json.loads((tiles_dir / "tileset.json").read_text())
        manifest = json.loads((tiles_dir / "manifest.json").read_text())
        tsm = tileset["asset"]["extras"]["tsm"]
        self.assertFalse(tsm["sourceObjectIdsReconciled"])
        self.assertTrue(tsm["visualizationOnly"])
        self.assertFalse(tsm["publicationEligible"])
        self.assertFalse(tsm["scientificAcceptanceEligible"])
        self.assertFalse(manifest["engineeringUse"])
        self.assertEqual(manifest["preview"]["verticalPlacementUnverifiedCount"], 1)
        self.assertFalse(result["publicationEligible"])
        self.assertEqual(tileset["root"]["children"][0]["extras"]["tsm"]["sourceRobustSpreadIndicatorM"], 0.25)

        sums = {}
        for line in (tiles_dir / "SHA256SUMS").read_text().splitlines():
            digest, name = line.split("  ", 1)
            sums[name] = digest
        self.assertEqual(set(sums), {"1.glb", "tileset.json", "manifest.json"})
        for name, digest in sums.items():
            self.assertEqual(hashlib.sha256((tiles_dir / name).read_bytes()).hexdigest(), digest)

    def test_seal_rejects_estimated_fallback_content(self):
        tiles_dir = self.root / "tiles"
        tiles_dir.mkdir()
        (tiles_dir / "1.glb").write_bytes(minimal_glb())
        write_json(tiles_dir / "tileset.json", {
            "asset": {"version": "1.1", "extras": {"tsm": {
                "authorityClass": "DERIVED", "engineeringUse": False, "regulatoryUse": False,
            }}},
            "root": {"children": [{"extras": {"tsm": {"sourceObjectId": 1}}}]},
        })
        write_json(tiles_dir / "manifest.json", {
            "content": ["1.glb"],
            "input": {
                "featureCount": 1, "tileCount": 1,
                "heightSources": {"ESTIMATED_FALLBACK_INFORMATIONAL_ONLY": 1},
                "explicitScreeningEstimateCount": 1,
            },
        })
        receipt_path = self.root / "receipt.json"
        write_json(receipt_path, {
            "productClass": sample.PRODUCT_CLASS,
            "publicationEligible": False,
            "scientificAcceptanceEligible": False,
            "engineeringUse": False,
            "regulatoryUse": False,
            "humanReviewStatus": "NOT_REVIEWED",
            "sampleEstimatedHeightCount": 0,
            "sampleDefaultOrOvertureHeightCount": 0,
            "sample": {
                "featureCount": 1,
                "selectedObjectIds": [1],
                "selectedObjectIdsSha256": sample.canonical_id_sha256([1]),
                "heightEvidenceCounts": {"OBSERVED": 1, "DERIVED": 0},
                "heightEvidenceByObjectId": [{
                    "objectId": 1, "heightProvenance": "OBSERVED",
                    "heightRobustSpreadIndicatorM": 0.25, "heightConfidence": "HIGH",
                }],
                "heightRobustSpreadIndicatorSummaryM": {
                    "min": 0.25, "max": 0.25, "mean": 0.25,
                    "interpretation": "robust point-cloud spread indicator; not survey accuracy or a confidence interval",
                },
                "heightConfidenceCounts": {"HIGH": 1, "MEDIUM": 0, "LOW": 0},
            },
            "sourceInventory": {
                "featureCount": 1,
                "receiptSha256": "a" * 64,
                "officialSortedObjectIdsSha256": "b" * 64,
            },
            "sourceData": {"featureCount": 1, "mergedGeoJsonSha256": "c" * 64},
        })
        with self.assertRaisesRegex(ValueError, "estimated fallback"):
            sample.seal_visualization_tiles(tiles_dir, receipt_path)


if __name__ == "__main__":
    unittest.main()
