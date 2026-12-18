import unittest
from backend.engineering.floodplain_pe_suite import (
    compute_mannings_channel,
    compute_rational_peak,
    compute_scs_cn_runoff,
    evaluate_elevation_certificate,
    evaluate_rr2_readiness,
    get_pe_pls_standards_registry,
)


class TestFloodplainPESuite(unittest.TestCase):
    def test_elevation_certificate_and_tb1_vents(self):
        out = evaluate_elevation_certificate(
            bfe_ft_navd88=369.0,
            lag_ft_navd88=362.0,
            lfe_ft_navd88=371.5,
            freeboard_required_ft=2.0,
            enclosed_area_sqft=600.0,
            opening_count=4,
            net_open_area_sqin=640.0,
            max_opening_bottom_above_grade_ft=0.75,
        )
        o = out["outputs"]
        self.assertAlmostEqual(o["first_floor_height_ft"], 9.5)
        self.assertAlmostEqual(o["freeboard_ft"], 2.5)
        self.assertTrue(o["meets_freeboard"])
        self.assertFalse(o["lag_at_or_above_bfe_for_loma_screening"])
        self.assertTrue(o["flood_openings_tb1"]["compliant"])
        self.assertEqual(out["seal_status"], "REQUIRES_LICENSED_PLS_OR_PE_REVIEW")

    def test_ec_fail_closed_datum(self):
        with self.assertRaises(ValueError):
            evaluate_elevation_certificate(bfe_ft_navd88=369.0, lag_ft_navd88=362.0, lfe_ft_navd88=371.0, vertical_datum="NGVD29")

    def test_mannings_rectangular_and_normal_depth_roundtrip(self):
        given = compute_mannings_channel(bottom_width_ft=10.0, side_slope_z=0.0, depth_ft=4.0, slope_ft_per_ft=0.001, mannings_n=0.03)
        q = given["outputs"]["discharge_cfs"]
        solved = compute_mannings_channel(bottom_width_ft=10.0, side_slope_z=0.0, target_discharge_cfs=q, slope_ft_per_ft=0.001, mannings_n=0.03)
        self.assertAlmostEqual(solved["outputs"]["depth_ft"], 4.0, places=3)
        self.assertEqual(given["outputs"]["flow_regime"], "SUBCRITICAL")

    def test_rational_peak(self):
        out = compute_rational_peak(runoff_coeff_c=0.5, intensity_in_hr=4.0, area_acres=10.0)
        self.assertAlmostEqual(out["outputs"]["peak_discharge_cfs"], 20.0)

    def test_scs_cn_runoff_tr55(self):
        # P=4 in, CN=80 -> S=2.5 in, Ia=0.5 in, Q=(3.5^2)/(3.5+2.5)=12.25/6=2.0417 in
        out = compute_scs_cn_runoff(precipitation_in=4.0, curve_number=80.0, area_acres=12.0)
        self.assertAlmostEqual(out["outputs"]["max_retention_s_in"], 2.5)
        self.assertAlmostEqual(out["outputs"]["initial_abstraction_ia_in"], 0.5)
        self.assertAlmostEqual(out["outputs"]["runoff_depth_in"], 2.0417, places=4)
        self.assertAlmostEqual(out["outputs"]["runoff_volume_acre_ft"], 2.0417, places=4)

    def test_rr2_readiness_and_standards(self):
        rr2 = evaluate_rr2_readiness(has_elevation_certificate=True, first_floor_height_ft=3.5, machinery_above_bfe=True, has_compliant_tb1_vents=True)
        self.assertEqual(rr2["outputs"]["readiness_score"], "4/5")
        std = get_pe_pls_standards_registry()
        self.assertTrue(std["human_authority_final"])
        self.assertGreaterEqual(len(std["standards"]), 8)


if __name__ == "__main__":
    unittest.main()
