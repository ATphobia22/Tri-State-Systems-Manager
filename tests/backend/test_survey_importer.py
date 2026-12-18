import unittest
from backend.engineering.survey_importer import (
    evaluate_865_iac_1_12_7,
    import_survey_csv,
    import_survey_landxml,
)


class TestSurveyImporter(unittest.TestCase):
    def test_csv_pnezd_valid_and_suburban_rpa(self):
        sample = """P,N,E,Z,D
1,1000.0,2000.0,361.998,CENTROID
2,1000.0,2200.0,362.014,CORNER_NW
3,1150.0,2000.0,360.442,CORNER_NE
"""
        out = import_survey_csv(sample, crs_epsg=2966, vertical_datum="NAVD88", geoid_model="GEOID18", survey_class="SUBURBAN", measured_rpa_ft=0.09)
        self.assertEqual(out["summary"]["point_count"], 3)
        self.assertAlmostEqual(out["summary"]["min_elevation"], 360.442)
        self.assertAlmostEqual(out["summary"]["max_elevation"], 362.014)
        self.assertAlmostEqual(out["accuracy_check"]["baseline_distance_ft"], 250.0)
        # 0.13 + 100e-6 * 250 = 0.155 ft
        self.assertAlmostEqual(out["accuracy_check"]["allowable_rpa_ft"], 0.155, places=4)
        self.assertTrue(out["accuracy_check"]["compliant"])
        self.assertEqual(len(out["payload_sha256"]), 64)

    def test_csv_penzd_swaps_order(self):
        sample = "10,5000.0,1000.0,369.0,BM1"
        out = import_survey_csv(sample, column_order="PENZD")
        self.assertEqual(out["points"][0]["easting"], 5000.0)
        self.assertEqual(out["points"][0]["northing"], 1000.0)

    def test_landxml_valid_and_urban_rpa(self):
        xml = """<?xml version="1.0"?>
        <LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2">
          <CgPoints>
            <CgPoint name="CP1" desc="LAG">1000.0 2000.0 362.10</CgPoint>
            <CgPoint name="CP2" desc="LFE">1000.0 3000.0 371.50</CgPoint>
          </CgPoints>
        </LandXML>"""
        out = import_survey_landxml(xml, crs_epsg=2966, survey_class="URBAN", measured_rpa_ft=0.11)
        # 0.07 + 50e-6 * 1000 = 0.12 ft
        self.assertAlmostEqual(out["accuracy_check"]["allowable_rpa_ft"], 0.12, places=4)
        self.assertTrue(out["accuracy_check"]["compliant"])

    def test_fail_closed_guards(self):
        sample = "1,100.0,200.0,361.0,PT"
        with self.assertRaises(ValueError):
            import_survey_csv(sample, crs_epsg=4326)  # Must be 2966 or 26916
        with self.assertRaises(ValueError):
            import_survey_csv(sample, vertical_datum="NGVD29")
        with self.assertRaises(ValueError):
            import_survey_csv(sample, geoid_model="GEOID12B")
        with self.assertRaises(ValueError):
            import_survey_csv("1,100,200,361,A\n1,101,201,362,B")  # Duplicate ID
        with self.assertRaises(ValueError):
            import_survey_landxml("<!DOCTYPE foo><LandXML/>")  # XXE / DTD rejected

    def test_route_survey_cap_865_iac_1_12_22(self):
        rpa = evaluate_865_iac_1_12_7(survey_class="RURAL", baseline_distance_ft=5000.0, measured_rpa_ft=0.60, is_route_survey=True)
        self.assertEqual(rpa["allowable_rpa_ft"], 0.5)
        self.assertFalse(rpa["compliant"])


if __name__ == "__main__":
    unittest.main()
