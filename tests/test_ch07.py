"""Regression tests for Chapter 7 open-loop load measurement lab."""

import unittest

from labs import ch07_load, common


class TestCh07Load(unittest.TestCase):
    def test_two_slots_passes_and_four_slots_holds(self):
        passed_two, dec_two, _, m_two = ch07_load._analyze(ch07_load.TWO)
        self.assertTrue(passed_two)
        self.assertEqual(dec_two, "ALLOW")
        self.assertEqual(m_two["p95_ticks"], 6)
        self.assertEqual(m_two["replies"], 4)

        passed_four, dec_four, _, m_four = ch07_load._analyze(ch07_load.FOUR)
        self.assertFalse(passed_four)
        self.assertEqual(dec_four, "HOLD")
        self.assertEqual(m_four["p95_ticks"], 2)
        self.assertEqual(m_four["failed"], ["C", "D"])

    def test_empty_and_end_boundary_hold(self):
        passed_empty, _, _, m_empty = ch07_load._analyze([])
        self.assertFalse(passed_empty)
        self.assertIsNone(m_empty["p95_ticks"])
        self.assertEqual(m_empty["unfinished"], ["A", "B", "C", "D"])

        boundary = [
            ("A", 0, 1, 3, "reply"),
            ("B", 0, 1, 4, "reply"),
            ("C", 3, 4, 6, "reply"),
            ("D", 4, 5, 10, "reply"),
        ]
        passed_b, _, _, m_b = ch07_load._analyze(boundary)
        self.assertFalse(passed_b)
        self.assertEqual(m_b["unfinished"], ["D"])

    def test_duplicate_id_rejected(self):
        with self.assertRaises(ValueError):
            ch07_load._analyze([("A", 0, 1, 3, "reply"), ("A", 0, 1, 3, "reply")])

    def test_overbooked_and_out_of_order_slots_hold(self):
        rows = list(ch07_load.TWO)
        rows[2] = ("C", 1, 2, 6, "reply")
        passed, decision, _, metrics = ch07_load._analyze(rows)
        self.assertFalse(passed)
        self.assertEqual(decision, "HOLD")
        self.assertFalse(metrics["schedule_ok"])
        self.assertEqual(metrics["replies"], 4)
        self.assertEqual(metrics["p95_ticks"], 6)

    def test_paper_and_campaign_reports(self):
        fixtures = common.load_fixtures()
        for mode in ("paper", "campaign"):
            report = common.run_chapter("ch07", mode, fixtures, ch07_load.evaluate_case)
            self.assertEqual(report["mismatches"], [])
            self.assertEqual(report["decision"], "ALLOW")


if __name__ == "__main__":
    unittest.main()
