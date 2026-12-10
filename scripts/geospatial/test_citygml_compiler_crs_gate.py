"""Fail-closed source CRS and vertical-reference contract tests for CityJSON."""
from __future__ import annotations

import unittest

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

    def test_malformed_vertical_datum_is_rejected(self) -> None:
        with self.assertRaisesRegex(CityGmlCompilerError, "verticalDatum must be a non-empty string"):
            compile_cityjson(cityjson({
                "referenceSystem": "EPSG:2966",
                "verticalDatum": " ",
            }))


if __name__ == "__main__":
    unittest.main()
