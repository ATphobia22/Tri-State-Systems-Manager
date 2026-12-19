import unittest
from backend.engineering.ec_pdf_parser import parse_ec_text


class TestEcPdfParser(unittest.TestCase):
    def test_full_ec_extraction_and_tb1_cross_check(self):
        sample = """
        FEMA Elevation Certificate (Sample)
        B2. NFIP Community Number: 180209
        Map/Panel Number: 18129C0300C
        B8. Flood Zone: AE
        Vertical Datum: NAVD88
        B9. Base Flood Elevation: 369.0
        C2.a. Top of Bottom Floor: 371.5
        C2.f. Lowest Adjacent Grade: 362.0
        C2.g. Highest Adjacent Grade: 362.6
        A8.b. 600
        A8.c. 4
        A8.d. 640
        Max Opening Bottom: 0.75
        """
        out = parse_ec_text(sample, freeboard_required_ft=2.0)
        self.assertEqual(out["status"], "CROSS_CHECKED")
        self.assertEqual(out["missing_required_fields"], [])
        self.assertEqual(out["extracted"]["cid"], "180209")
        self.assertEqual(out["extracted"]["firm_panel"], "18129C0300C")
        self.assertEqual(out["extracted"]["flood_zone"], "AE")
        self.assertTrue(out["cross_check"]["outputs"]["meets_freeboard"])
        self.assertTrue(out["cross_check"]["outputs"]["flood_openings_tb1"]["compliant"])
        self.assertEqual(len(out["payload_sha256"]), 64)

    def test_incomplete_extraction_flags_missing(self):
        out = parse_ec_text("Flood Zone: AE\nBase Flood Elevation: 369.0")
        self.assertEqual(out["status"], "INCOMPLETE_EXTRACTION")
        self.assertIn("vertical_datum", out["missing_required_fields"])
        self.assertIn("lag_ft", out["missing_required_fields"])

    def test_ngvd29_rejected_fail_closed(self):
        sample = """
        Vertical Datum: NGVD 29
        Base Flood Elevation: 369.0
        Lowest Floor Elevation: 371.0
        Lowest Adjacent Grade: 362.0
        """
        with self.assertRaises(ValueError):
            parse_ec_text(sample)

    def test_empty_rejected(self):
        with self.assertRaises(ValueError):
            parse_ec_text("   ")


if __name__ == "__main__":
    unittest.main()
