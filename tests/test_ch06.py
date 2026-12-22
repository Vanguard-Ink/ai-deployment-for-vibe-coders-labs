"""Regression tests for Chapter 6 GPU scheduling and KV block reuse lab."""

import unittest

from labs import ch06_batch, common


class TestCh06Batch(unittest.TestCase):
    def test_fixed_vs_continuous_schedule(self):
        fixed, _, _ = ch06_batch.schedule("fixed", ch06_batch.JOBS)
        cont, _, _ = ch06_batch.schedule("continuous", ch06_batch.JOBS)
        self.assertEqual(fixed["C"], ("DONE", 4, 5))
        self.assertEqual(cont["C"], ("DONE", 1, 2))

    def test_double_cancel_no_double_release(self):
        result, history, spent = ch06_batch.schedule(
            "continuous", ch06_batch.JOBS, cancels=[(1, "A"), (1, "A")])
        self.assertEqual(result["A"], ("CANCEL", 0, 1))
        self.assertEqual(spent["A"], 1)
        self.assertEqual(history[-1][2], 4)

    def test_oversize_request_blocked_before_queueing(self):
        result, history, _ = ch06_batch.schedule("continuous", [("X", 16, 1)])
        self.assertEqual(result["X"], ("BLOCK", "-", 0))
        self.assertEqual(history[-1][2], 4)

    def test_paper_and_campaign_reports(self):
        fixtures = common.load_fixtures()
        for mode in ("paper", "campaign"):
            report = common.run_chapter("ch06", mode, fixtures, ch06_batch.evaluate_case)
            self.assertEqual(report["mismatches"], [])
            self.assertEqual(report["decision"], "ALLOW")


if __name__ == "__main__":
    unittest.main()
