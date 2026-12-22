"""Regression tests for Chapter 10 prompt CI/CD pipeline lab."""

import unittest

from labs import ch10_prompt, common


class TestCh10Prompt(unittest.TestCase):
    def test_prompt_regression_holds_and_repair_issues_trial_record(self):
        rec_bad, dec_bad, _, m_bad = ch10_prompt._evaluate(
            "short", ch10_prompt.SHORT, 28, 3, [3, 4])
        self.assertIsNone(rec_bad)
        self.assertEqual(dec_bad, "HOLD")
        self.assertEqual((m_bad["matches"], m_bad["first_diff"]), (3, "09P"))

        rec_ok, dec_ok, _, m_ok = ch10_prompt._evaluate(
            "repair", ch10_prompt.REPAIR, 14, 4, [3, 4])
        self.assertIsNotNone(rec_ok)
        self.assertEqual(dec_ok, "ALLOW")
        self.assertEqual((m_ok["matches"], m_ok["first_diff"]), (4, "none"))

        # Changed byte or changed policy voids eligibility
        self.assertTrue(ch10_prompt.eligible(ch10_prompt.REPAIR, rec_ok, "R1"))
        self.assertFalse(ch10_prompt.eligible(ch10_prompt.REPAIR + b" ", rec_ok, "R1"))
        self.assertFalse(ch10_prompt.eligible(ch10_prompt.REPAIR, rec_ok, "R2"))

    def test_unsupported_fixture_preserved_after_repair(self):
        rows = dict(ch10_prompt.observe(14))
        self.assertEqual(rows["09H"], ("HOLD", "UNSUPPORTED", ()))
        self.assertEqual(rows["09P"], ("ALLOW", "SUPPORTED", ("Refund window: 14 days.",)))

    def test_paper_and_campaign_reports(self):
        fixtures = common.load_fixtures()
        for mode in ("paper", "campaign"):
            report = common.run_chapter("ch10", mode, fixtures, ch10_prompt.evaluate_case)
            self.assertEqual(report["mismatches"], [])
            self.assertEqual(report["decision"], "ALLOW")


if __name__ == "__main__":
    unittest.main()
