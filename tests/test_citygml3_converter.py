"""Unit tests for CityGML 3.0 XML & CityJSON 2.0 converter."""
from __future__ import annotations

import unittest
from citygml_pipeline.citygml3_converter import (
    CityGml3BuildingRecord,
    to_citygml_3_0_xml,
    to_cityjson_2_0,
)


class CityGml3ConverterTests(unittest.TestCase):
    def test_cityjson_2_0_and_citygml_3_0_roundtrip(self):
        rec = CityGml3BuildingRecord(
            gml_id="GML_MV_001",
            county_fips="18129",
            horizontal_crs="EPSG:2966",
            ground_elev_ft_navd88=395.2,
            roof_elev_ft_navd88=418.7,
            footprint_xy=[(2774100.0, 965200.0), (2774140.0, 965200.0), (2774140.0, 965230.0), (2774100.0, 965230.0)],
            dynamizer_wse_ft=391.0,
        )
        cj = to_cityjson_2_0([rec])
        self.assertEqual(cj["type"], "CityJSON")
        self.assertEqual(cj["version"], "2.0")
        self.assertEqual(cj["metadata"]["verticalDatum"], "NAVD88")
        self.assertEqual(cj["CityObjects"]["GML_MV_001"]["attributes"]["freeboardFt"], 4.2)
        self.assertEqual([g["lod"] for g in cj["CityObjects"]["GML_MV_001"]["geometry"]], ["0", "1", "2", "3", "4"])
        self.assertIn("appearance", cj)
        self.assertGreaterEqual(len(cj["appearance"]["materials"]), 5)
        self.assertGreaterEqual(len(cj["appearance"]["textures"]), 5)

        xml = to_citygml_3_0_xml([rec])
        self.assertIn("http://www.opengis.net/citygml/3.0", xml)
        self.assertIn('<dyn:Dynamizer gml:id="GML_MV_001_DYN_WSE">', xml)
        self.assertIn('<app:Appearance gml:id="TRISTATE_PBR_APPEARANCE">', xml)
        self.assertIn('<app:X3DMaterial', xml)
        self.assertIn('<app:ParameterizedTexture', xml)

    def test_rejects_unprojected_epsg_3857(self):
        bad = CityGml3BuildingRecord(
            gml_id="BAD_3857",
            county_fips="18129",
            horizontal_crs="EPSG:3857",
            ground_elev_ft_navd88=395.0,
            roof_elev_ft_navd88=410.0,
            footprint_xy=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)],
        )
        with self.assertRaises(ValueError):
            to_cityjson_2_0([bad])


if __name__ == "__main__":
    unittest.main()
