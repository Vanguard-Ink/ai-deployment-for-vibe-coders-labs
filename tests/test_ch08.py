"""Regression tests for Chapter 8 capacity scaling and allowance lab."""

import unittest

from labs import ch08_scale, common


class TestCh08Scale(unittest.TestCase):
    def test_cold_floor_holds_and_warm_floor_passes(self):
        ok0, starts0, early0, _ = ch08_scale._burst(0)
        self.assertFalse(ok0)
        self.assertEqual(starts0, [2, 2, 2, 2])
        self.assertEqual(early0, 0)

        ok1, starts1, early1, _ = ch08_scale._burst(1)
        self.assertTrue(ok1)
        self.assertEqual(starts1, [0, 0, 2, 2])
        self.assertEqual(early1, 2)

    def test_gateway_allowance_survives_restart_and_blocks_conflict(self):
        remaining = {"A": 5, "B": 5}
        record = {}
        self.assertEqual(ch08_scale.reserve(remaining, record, ("A", 1), "p", 2), "ALLOW")
        self.assertEqual(remaining["A"], 3)
        self.assertEqual(ch08_scale.reserve(remaining, record, ("A", 1), "p", 2), "REUSE")
        self.assertEqual(remaining["A"], 3)
        self.assertEqual(ch08_scale.reserve(remaining, record, ("A", 1), "q", 2), "BLOCK")
        self.assertEqual(remaining["A"], 3)
        self.assertEqual(ch08_scale.reserve(remaining, record, ("A", 2), "p", 2), "ALLOW")
        self.assertEqual(remaining["A"], 1)
        self.assertEqual(ch08_scale.reserve(remaining, record, ("A", 3), "p", 2), "HOLD")
        self.assertEqual(remaining["A"], 1)
        self.assertEqual(remaining["B"], 5)

    def test_extra_offer_unfinished_at_window_boundary_holds(self):
        arrivals = [0, 0, 1, 1, 1]
        terminals = [3, 4, 6, 7, 10]
        passed, replies, tail, _, metrics = ch08_scale._load_analysis(arrivals, terminals)
        self.assertFalse(passed)
        self.assertEqual(replies, 4)
        self.assertEqual(tail, 6)
        self.assertEqual(metrics["offered"], 5)
        self.assertEqual(len(metrics["unfinished"]), 1)

    def test_paper_and_campaign_reports(self):
        fixtures = common.load_fixtures()
        for mode in ("paper", "campaign"):
            report = common.run_chapter("ch08", mode, fixtures, ch08_scale.evaluate_case)
            self.assertEqual(report["mismatches"], [])
            self.assertEqual(report["decision"], "ALLOW")


if __name__ == "__main__":
    unittest.main()
