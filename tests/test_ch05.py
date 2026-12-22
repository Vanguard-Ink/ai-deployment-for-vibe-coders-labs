"""Regression tests for Chapter 5 readiness gates lab."""

import unittest

from labs import ch05_ready, common


class TestCh05Ready(unittest.TestCase):
    def test_startup_sequence_and_restart_fence(self):
        st = (1, 0)
        for event in ("port", "bundle", "loaded"):
            st = ch05_ready.step(st, event, 1)
            self.assertEqual(ch05_ready.admit(st), "HOLD")
        st = ch05_ready.step(st, "probes", 1, ch05_ready.PROBE)
        self.assertEqual(st, (1, 4))
        self.assertEqual(ch05_ready.admit(st), "ALLOW")

        # First token alone produces no public effect
        token = dict(ch05_ready.TRUSTED, final=False, checked=False)
        self.assertEqual(ch05_ready.exposure(st, ch05_ready.TRUSTED, token), ("HOLD", 0))
        final = dict(ch05_ready.TRUSTED, final=True, checked=True)
        self.assertEqual(ch05_ready.exposure(st, ch05_ready.TRUSTED, final), ("ALLOW", 1))

        # Missing scope keeps worker out of rotation
        missing = ch05_ready.step((1, 3), "probes", 1, dict(ch05_ready.PROBE, scope=""))
        self.assertEqual(ch05_ready.admit(missing), "HOLD")

        # Restart clears readiness flags; stale gen-1 probe ignored
        st = ch05_ready.step(st, "restart", 2)
        self.assertEqual(st, (2, 0))
        st = ch05_ready.step(st, "probes", 1, ch05_ready.PROBE)
        self.assertEqual(st, (2, 0))
        self.assertEqual(ch05_ready.admit(st), "HOLD")

    def test_paper_and_campaign_reports(self):
        fixtures = common.load_fixtures()
        paper = common.run_chapter("ch05", "paper", fixtures, ch05_ready.evaluate_case)
        self.assertEqual(paper["mismatches"], [])
        self.assertEqual(paper["decision"], "HOLD")
        campaign = common.run_chapter("ch05", "campaign", fixtures, ch05_ready.evaluate_case)
        self.assertEqual(campaign["mismatches"], [])
        self.assertEqual(campaign["decision"], "ALLOW")


if __name__ == "__main__":
    unittest.main()
