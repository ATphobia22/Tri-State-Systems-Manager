import unittest
from backend.adapters.loma_screening import evaluate_loma_pathways, screen_property_floodplain


class TestLomaScreening(unittest.TestCase):
    def test_bonebank_centroid_screening_below_bfe(self):
        def fake_fetch(url, timeout_s):
            if "MapServer/28" in url:
                return {"features": [{"attributes": {"DFIRM_ID": "18129C", "FLD_ZONE": "AE", "SFHA_TF": "T", "STATIC_BFE": -9999.0, "SOURCE_CIT": "18129C_STUDY3"}}]}
            if "MapServer/3" in url:
                return {"features": [{"attributes": {"DFIRM_ID": "18129C", "FIRM_PAN": "18129C0300C", "EFF_DATE": 1415145600000, "SCALE": "24000", "PANEL_TYP": "Countywide, Panel Printed"}}]}
            if "MapServer/22" in url:
                return {"features": [{"attributes": {"DFIRM_ID": "18129C", "POL_NAME1": "POSEY COUNTY", "CID": "180209", "CO_FIPS": "129", "ST_FIPS": "18"}}]}
            if "MapServer/14" in url:
                return {"features": [{"attributes": {"XS_LN_ID": "18129C_17", "WSEL_REG": 369.1, "V_DATUM": "NAVD88", "SOURCE_CIT": "18129C_STUDY3"}}]}
            if "MapServer/16" in url:
                return {"features": [{"attributes": {"ELEV": 369.0, "V_DATUM": "NAVD88", "SOURCE_CIT": "18129C_STUDY3"}}]}
            if "MapServer/1" in url:
                return {"features": []}
            if "epqs.nationalmap.gov" in url:
                return {"value": 361.9983869, "attributes": {"AcquisitionDate": "10/3/2020"}}
            if "FloodHazard_BestAvai_DNR_Water_PROD" in url:
                return {"features": [{"attributes": {"objectid": 3665, "dfirm_id": "18129C", "fld_zone": "AE", "sfha_tf": "T", "source_dnr": "NFHL"}}]}
            return {}

        out = screen_property_floodplain(
            lon=-88.00535128,
            lat=37.84579909,
            address="13101 Bonebank Road, Mount Vernon, IN 47620",
            state="IN",
            fetcher=fake_fetch,
        )
        self.assertEqual(out["fema_nfhl"]["firm_panels"][0]["firm_pan"], "18129C0300C")
        self.assertEqual(out["fema_nfhl"]["firm_panels"][0]["eff_date"], "2014-11-05")
        self.assertEqual(out["fema_nfhl"]["community"]["cid"], "180209")
        self.assertAlmostEqual(out["fema_nfhl"]["reference_bfe_ft_navd88"], 369.0)
        self.assertAlmostEqual(out["usgs_3dep_epqs"]["centroid_dem_ft"], 361.998)
        self.assertEqual(out["screening"]["pathways"]["LOMA"]["status"], "SCREENING_BELOW_BFE_SURVEY_REQUIRED")
        self.assertAlmostEqual(out["screening"]["margin_vs_reference_bfe_ft"], -7.002)
        self.assertEqual(len(out["payload_sha256"]), 64)

    def test_surveyed_lag_above_bfe_natural_vs_fill(self):
        nat = evaluate_loma_pathways(
            fld_zone="AE", sfha_tf="T", reference_bfe_ft_navd88=369.0,
            surveyed_lag_ft_navd88=370.5, on_engineered_fill=False,
        )
        self.assertEqual(nat["pathways"]["LOMA"]["status"], "POTENTIAL_LOMA_CANDIDATE")

        fill = evaluate_loma_pathways(
            fld_zone="AE", sfha_tf="T", reference_bfe_ft_navd88=369.0,
            surveyed_lag_ft_navd88=370.5, on_engineered_fill=True,
        )
        self.assertEqual(fill["pathways"]["LOMA"]["status"], "INELIGIBLE_USE_LOMR_F")
        self.assertTrue(fill["pathways"]["LOMR_F"]["eligible_to_evaluate"])

    def test_fail_closed_datum_guard(self):
        with self.assertRaises(ValueError):
            evaluate_loma_pathways(fld_zone="AE", sfha_tf="T", reference_bfe_ft_navd88=369.0, vertical_datum="NGVD29")

    def test_outside_sfha(self):
        out = evaluate_loma_pathways(fld_zone="X", sfha_tf="F", reference_bfe_ft_navd88=None)
        self.assertEqual(out["pathways"]["LOMA"]["status"], "LIKELY_NOT_NEEDED_OUTSIDE_SFHA")


if __name__ == "__main__":
    unittest.main()
