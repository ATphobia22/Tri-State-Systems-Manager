"""Fail-closed source CRS and vertical-reference contract tests for CityJSON."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from citygml_compiler import (
    CityGmlCompilerError,
    compile_cityjson,
    result_to_geojson,
    result_to_space_graph,
)


def cityjson(metadata: dict | None = None) -> dict:
    return {
        "type": "CityJSON",
        "version": "2.0",
        "metadata": metadata or {},
        "vertices": [[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0]],
        "CityObjects": {
            "building-1": {
                "type": "Building",
                "geometry": [{
                    "type": "MultiSurface",
                    "lod": "1",
                    "boundaries": [[[0, 1, 2, 3]]],
                }],
            }
        },
    }


class CityJsonCrsGateTests(unittest.TestCase):
    def test_missing_reference_system_is_rejected_instead_of_defaulting_to_wgs84(self) -> None:
        with self.assertRaisesRegex(CityGmlCompilerError, "metadata.referenceSystem is required"):
            compile_cityjson(cityjson())

    def test_empty_reference_system_is_rejected(self) -> None:
        with self.assertRaisesRegex(CityGmlCompilerError, "metadata.referenceSystem is required"):
            compile_cityjson(cityjson({"referenceSystem": "  "}))

    def test_ambiguous_non_epsg_reference_system_is_rejected(self) -> None:
        with self.assertRaisesRegex(CityGmlCompilerError, "unsupported or ambiguous"):
            compile_cityjson(cityjson({"referenceSystem": "local engineering grid"}))

    def test_unsupported_epsg_code_is_rejected(self) -> None:
        with self.assertRaisesRegex(CityGmlCompilerError, "unsupported CityJSON horizontal CRS"):
            compile_cityjson(cityjson({"referenceSystem": "https://www.opengis.net/def/crs/EPSG/0/999999"}))

    def test_ogc_urn_and_compact_epsg_identifiers_are_supported(self) -> None:
        urn = compile_cityjson(cityjson({
            "referenceSystem": "urn:ogc:def:crs:EPSG::4326"
        }))
        compact = compile_cityjson(cityjson({"referenceSystem": "EPSG:4326"}))
        self.assertEqual(urn.crs, "EPSG:4326")
        self.assertEqual(compact.crs, "EPSG:4326")

    def test_epsg_code_embedded_in_arbitrary_text_is_rejected(self) -> None:
        with self.assertRaisesRegex(CityGmlCompilerError, "invalid EPSG CRS identifier"):
            compile_cityjson(cityjson({
                "referenceSystem": "local engineering grid EPSG:26916"
            }))

    def test_conflicting_vertical_reference_metadata_is_rejected(self) -> None:
        with self.assertRaisesRegex(CityGmlCompilerError, "conflicting vertical datum metadata"):
            compile_cityjson(cityjson({
                "referenceSystem": "EPSG:26916",
                "verticalDatum": "NAVD88",
                "verticalCRS": "EPSG:5703",
            }))

    def test_supported_projected_crs_is_preserved_without_reprojection(self) -> None:
        result = compile_cityjson(cityjson({
            "referenceSystem": "https://www.opengis.net/def/crs/EPSG/0/26916"
        }))
        self.assertEqual(result.crs, "EPSG:26916")
        self.assertEqual(result.stats["crs_allowed"], 1)
        self.assertIsNone(result.vertical_datum)

    def test_explicit_vertical_datum_is_preserved_but_never_marked_verified(self) -> None:
        result = compile_cityjson(cityjson({
            "referenceSystem": "EPSG:2966",
            "verticalDatum": "NAVD88",
        }))
        self.assertEqual(result.vertical_datum, "NAVD88")
        graph = result_to_space_graph(result)
        self.assertEqual(graph["verticalDatum"], "NAVD88")
        self.assertFalse(graph["verticalDatumVerified"])
        feature = result_to_geojson(result)["features"][0]
        self.assertEqual(feature["properties"]["sourceVerticalDatum"], "NAVD88")
        self.assertFalse(feature["properties"]["verticalDatumVerified"])

    def test_missing_vertical_datum_remains_unknown(self) -> None:
        result = compile_cityjson(cityjson({"referenceSystem": "EPSG:4326"}))
        self.assertIsNone(result.vertical_datum)
        graph = result_to_space_graph(result)
        self.assertIsNone(graph["verticalDatum"])
        self.assertFalse(graph["verticalDatumVerified"])

    def test_asce38_extension_schema_declares_prefixed_building_attributes(self) -> None:
        extension_path = Path(__file__).resolve().parents[2] / "schemas" / "tsm-asce38.ext.json"
        extension = json.loads(extension_path.read_text(encoding="utf-8"))
        self.assertEqual(extension["type"], "CityJSONExtension")
        self.assertEqual(extension["versionCityJSON"], "2.0")
        self.assertEqual(extension["url"], "https://raw.githubusercontent.com/ATphobia22/Tri-State-Systems-Manager/main/schemas/tsm-asce38.ext.json")
        attributes = extension["extraAttributes"]["Building"]
        self.assertNotIn("properties", attributes)
        self.assertEqual(set(attributes), {
            "+TSM_ASCE38_ql",
            "+TSM_ASCE38_height_source",
            "+TSM_ASCE38_vertical_datum",
        })
        self.assertEqual(attributes["+TSM_ASCE38_ql"]["enum"], ["QL-A", "QL-B", "QL-C", "QL-D"])
        self.assertEqual(attributes["+TSM_ASCE38_height_source"]["enum"], ["OBSERVED", "DERIVED"])
        self.assertEqual(attributes["+TSM_ASCE38_vertical_datum"]["enum"], ["NAVD88", "ellipsoid"])
        self.assertIn("+tsm_manifest", extension["extraRootProperties"])
        self.assertEqual(extension["extraCityObjects"], {})
        self.assertEqual(extension["extraSemanticSurfaces"], {})

    def test_asce38_attributes_survive_compilation_without_certification_promotion(self) -> None:
        doc = cityjson({
            "referenceSystem": "https://www.opengis.net/def/crs/EPSG/0/26916",
            "verticalDatum": "NAVD88",
        })
        doc["CityObjects"]["building-1"]["attributes"] = {
            "+TSM_ASCE38_ql": "QL-B",
            "+TSM_ASCE38_height_source": "OBSERVED",
            "+TSM_ASCE38_vertical_datum": "NAVD88",
        }
        result = compile_cityjson(doc)
        feature = result_to_geojson(result)["features"][0]
        properties = feature["properties"]
        self.assertEqual(properties["tsmAsce38QualityLevel"], "QL-B")
        self.assertEqual(properties["tsmAsce38HeightSource"], "OBSERVED")
        self.assertEqual(properties["sourceVerticalDatum"], "NAVD88")
        self.assertEqual(properties["sourceHorizontalCrs"], "EPSG:26916")
        self.assertEqual(properties["authorityClass"], "DERIVED")
        self.assertFalse(properties["verticalDatumVerified"])
        self.assertFalse(properties["engineeringUse"])
        self.assertFalse(properties["regulatoryUse"])

    def test_malformed_vertical_datum_is_rejected(self) -> None:
        with self.assertRaisesRegex(CityGmlCompilerError, "verticalDatum must be a non-empty string"):
            compile_cityjson(cityjson({
                "referenceSystem": "EPSG:2966",
                "verticalDatum": " ",
            }))


if __name__ == "__main__":
    unittest.main()
