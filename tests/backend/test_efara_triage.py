import unittest
from backend.adapters.indiana_dnr_best_available import evaluate_efara_triage


class TestEfaraTriage(unittest.TestCase):
    def test_compliant_freeboard_no_review_triggers(self):
        out = evaluate_efara_triage(
            lowest_floor_ft=382.5,
            bfe_ft=380.0,
            vertical_datum="NAVD88",
            source_dnr="IDNR_MR",
            map_scale=12000,
        )
        self.assertEqual(out["epistemic_class"], "DERIVED")
        self.assertTrue(out["human_authority_final"])
        self.assertEqual(out["authority_class"], "STATE_BEST_AVAILABLE_PLANNING_ONLY")
        self.assertAlmostEqual(out["freeboard_margin_ft"], 2.5)
        self.assertTrue(out["meets_freeboard_screening"])
        self.assertFalse(out["requires_dnr_staff_review"])
        self.assertEqual(len(out["payload_sha256"]), 64)

    def test_all_five_dnr_staff_review_triggers(self):
        out = evaluate_efara_triage(
            lowest_floor_ft=380.0,
            bfe_ft=None,
            nearest_fep_same_stream=False,
            has_delineated_floodway=False,
            has_mapped_floodplain=False,
            in_other_stream_floodplain_without_floodway=True,
            upstream_drainage_sqmi=2.4,
            fld_zone="A",
            has_basement=True,
            map_scale=6000,
        )
        self.assertTrue(out["requires_dnr_staff_review"])
        self.assertEqual(len(out["dnr_staff_review_triggers"]), 5)
        self.assertTrue(out["fara_recommended"])
        self.assertEqual(len(out["fara_triggers"]), 3)
        self.assertIsNotNone(out["has_basement_note"])

    def test_fail_closed_datum_and_scale_guards(self):
        with self.assertRaises(ValueError):
            evaluate_efara_triage(lowest_floor_ft=380.0, bfe_ft=378.0, vertical_datum="NGVD29")
        with self.assertRaises(ValueError):
            evaluate_efara_triage(lowest_floor_ft=380.0, bfe_ft=378.0, map_scale=5000)
        with self.assertRaises(ValueError):
            evaluate_efara_triage(lowest_floor_ft=float("nan"), bfe_ft=378.0)

    def test_below_freeboard_flagged_false(self):
        out = evaluate_efara_triage(lowest_floor_ft=381.0, bfe_ft=380.0, freeboard_required_ft=2.0)
        self.assertAlmostEqual(out["freeboard_margin_ft"], 1.0)
        self.assertFalse(out["meets_freeboard_screening"])


if __name__ == "__main__":
    unittest.main()
