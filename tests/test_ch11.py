"""Regression tests for Chapter 11 canary rollout, rollback, and recovery lab."""

import unittest

from labs import ch11_rollout, common


class TestCh11Rollout(unittest.TestCase):
    def test_canary_discrepancy_rollback_and_verified_recovery(self):
        g = ch11_rollout.state()
        self.assertEqual(ch11_rollout.admit(g, "08N", 9), "T")
        rows, _ = ch11_rollout._replay(ch11_rollout.CHANGED, g)
        self.assertEqual(ch11_rollout.compare(rows), (0, "08N"))
        self.assertEqual(g["width"], 0)
        self.assertTrue(g["paused"])
        self.assertEqual(len(g["quarantine"]), 2)
        self.assertEqual(g["sends"], 0)

        probes = [
            ("08N", ("HOLD", "EMPTY", ())),
            ("01P", ("ALLOW", "MATCH", ("draft",))),
        ]
        profile = ({"A": (12, 1), "B": (12, 1)}, [3, 4], 0, True, True)
        self.assertEqual(
            ch11_rollout.recover(g, ch11_rollout.PINS.copy(), "R2", True, probes, profile),
            "PAUSED",
        )
        self.assertEqual(
            ch11_rollout.recover(g, ch11_rollout.PINS.copy(), "R1", True, probes, profile),
            "RECOVERED",
        )
        self.assertEqual(ch11_rollout.admit(g, "08N", 0), "HOLD")
        self.assertEqual(ch11_rollout.admit(g, "new", 0), "S")
        self.assertEqual(ch11_rollout.refund_again(g, "R17"), ("BLOCK", "REPLAY", ()))

        windows = [(w, profile) for w in (1, 5, 10)]
        dec, _ = ch11_rollout._clean_stages(windows, (ch11_rollout.CLEAN, "R1"))
        self.assertEqual(dec, "PROMOTE")

    def test_paper_and_integrated_campaign_reports(self):
        fixtures = common.load_fixtures()
        paper = common.run_chapter("ch11", "paper", fixtures, ch11_rollout.evaluate_case)
        self.assertEqual(paper["mismatches"], [])
        self.assertEqual(paper["decision"], "PROMOTE")

        campaign = common.run_chapter("ch11", "campaign", fixtures, ch11_rollout.evaluate_case)
        self.assertEqual(campaign["mismatches"], [])
        self.assertEqual(campaign["decision"], "PROMOTE")
        by_id = {row["id"]: row for row in campaign["rows"]}
        self.assertEqual(by_id["ch11-discrepancy"]["decision"], "HOLD")
        self.assertEqual(by_id["ch11-discrepancy"]["metrics"]["matched"], 20)
        self.assertEqual(by_id["ch11-clean"]["decision"], "PROMOTE")
        self.assertEqual(by_id["ch11-clean"]["metrics"]["matched"], 22)


if __name__ == "__main__":
    unittest.main()
