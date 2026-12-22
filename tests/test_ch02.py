"""Regression tests for Chapter 2 model fit and working memory lab."""

import unittest

from labs import ch02_fit, common


class TestCh02Fit(unittest.TestCase):
    def test_packed_bytes_exact_and_odd(self):
        self.assertEqual(ch02_fit.packed_bytes(4_294_967_296, 16), 8_589_934_592)
        self.assertEqual(ch02_fit.packed_bytes(4_294_967_296, 8), 4_294_967_296)
        self.assertEqual(ch02_fit.packed_bytes(4_294_967_296, 4), 2_147_483_648)
        self.assertEqual(ch02_fit.packed_bytes(1001, 4), 501)

    def test_unsupported_format_rejected(self):
        with self.assertRaises(ValueError):
            ch02_fit.packed_bytes(1024, 2)

    def test_8192_and_8191_mib_boundary(self):
        rows, dec_ok, bits_ok = ch02_fit.evaluate(
            ch02_fit.PARAMETERS, ch02_fit.OTHER, 8192, ch02_fit.PROPOSALS, 14)
        self.assertEqual((dec_ok, bits_ok), ("ALLOW", 8))
        self.assertEqual([r[2] for r in rows], [12288, 8192, 6144])

        _, dec_hold, bits_hold = ch02_fit.evaluate(
            ch02_fit.PARAMETERS, ch02_fit.OTHER, 8191, ch02_fit.PROPOSALS, 14)
        self.assertEqual((dec_hold, bits_hold), ("HOLD", None))

    def test_paper_and_campaign_reports(self):
        fixtures = common.load_fixtures()
        for mode in ("paper", "campaign"):
            report = common.run_chapter("ch02", mode, fixtures, ch02_fit.evaluate_case)
            self.assertEqual(report["mismatches"], [])
            self.assertEqual(report["decision"], "ALLOW")


if __name__ == "__main__":
    unittest.main()
