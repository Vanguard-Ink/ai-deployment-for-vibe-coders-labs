"""Regression tests for Chapter 9 serving window cost and ledger lab."""

import unittest

from labs import ch09_ledger, common


class TestCh09Ledger(unittest.TestCase):
    def test_integer_cross_multiplication_ceiling(self):
        self.assertTrue(ch09_ledger.passes(42, 3))
        self.assertFalse(ch09_ledger.passes(43, 3))
        self.assertFalse(ch09_ledger.passes(40, 0))
        self.assertEqual(ch09_ledger.ratio(40, 3), "40/3")
        self.assertIsNone(ch09_ledger.ratio(40, 0))

    def test_zero_deliveries_missing_meter_and_duplicate_terminal_hold(self):
        zero_terms = [("A", 2, "reject"), ("B", 4, "reject"),
                      ("C", 3, "reject"), ("D", 4, "reject")]
        dec, _, trace, metrics = ch09_ledger._evaluate(
            ch09_ledger.METER, zero_terms, ch09_ledger.FEES)
        self.assertEqual(dec, "HOLD")
        self.assertIsNone(metrics["fleet_ratio"])
        self.assertIn("undefined: zero checked deliveries", trace)

        dec_m, _, trace_m, _ = ch09_ledger._evaluate(
            ch09_ledger.METER[:-1], ch09_ledger.TERMINALS, ch09_ledger.FEES)
        self.assertEqual(dec_m, "HOLD")
        self.assertIn("HOLD incomplete meter ratio None", trace_m)

        dec_d, _, trace_d, _ = ch09_ledger._evaluate(
            ch09_ledger.METER, ch09_ledger.TERMINALS + [("A", 2, "reply")],
            ch09_ledger.FEES)
        self.assertEqual(dec_d, "HOLD")
        self.assertIn("HOLD duplicate terminal ratio None", trace_d)

    def test_boolean_meter_and_fee_keys_do_not_match_integers(self):
        rows = list(ch09_ledger.METER)
        rows[0] = ("R0", False, "busy")
        fees = [("C", True, 4)]
        for meter, charges in ((rows, ch09_ledger.FEES), (ch09_ledger.METER, fees)):
            with self.subTest(meter=meter, fees=charges):
                dec, _, _, metrics = ch09_ledger._evaluate(
                    meter, ch09_ledger.TERMINALS, charges)
                self.assertEqual(dec, "HOLD")
                self.assertIsNone(metrics["ratio"])

    def test_paper_and_campaign_reports(self):
        fixtures = common.load_fixtures()
        paper = common.run_chapter("ch09", "paper", fixtures, ch09_ledger.evaluate_case)
        self.assertEqual(paper["mismatches"], [])
        self.assertEqual(paper["decision"], "HOLD")
        campaign = common.run_chapter("ch09", "campaign", fixtures, ch09_ledger.evaluate_case)
        self.assertEqual(campaign["mismatches"], [])
        self.assertEqual(campaign["decision"], "ALLOW")


if __name__ == "__main__":
    unittest.main()
