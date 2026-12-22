"""Regression tests for Chapter 3 local-only routes lab."""

import unittest

from labs import ch03_local, common


class TestCh03Local(unittest.TestCase):
    def test_prefers_ollama_service_when_ready(self):
        self.assertEqual(
            ch03_local.choose(ch03_local.DEVICE, "draft"),
            ("ALLOW", "ollama", "DRAFT", 0),
        )

    def test_embedded_boundary_and_denials(self):
        down = dict(ch03_local.DEVICE, service_ready=False, free_mib=3072, battery=20)
        self.assertEqual(ch03_local.choose(down, "draft"), ("ALLOW", "embedded", "DRAFT", 0))
        self.assertEqual(
            ch03_local.choose(dict(down, battery=19), "draft"),
            ("HOLD", "-", "NO_LOCAL_ROUTE", 0),
        )
        self.assertEqual(
            ch03_local.choose(dict(down, free_mib=3071), "draft"),
            ("HOLD", "-", "NO_LOCAL_ROUTE", 0),
        )
        self.assertEqual(
            ch03_local.choose(dict(down, embedded_pin="E2"), "draft"),
            ("HOLD", "-", "NO_LOCAL_ROUTE", 0),
        )
        self.assertEqual(
            ch03_local.choose(dict(ch03_local.DEVICE, revision="R0"), "draft"),
            ("HOLD", "-", "POLICY", 0),
        )
        self.assertEqual(
            ch03_local.choose(ch03_local.DEVICE, "refund"),
            ("HOLD", "-", "ONLINE_REVIEW", 0),
        )

    def test_zero_remote_sends_across_governed_cases(self):
        fixtures = common.load_fixtures()
        for mode in ("paper", "campaign"):
            report = common.run_chapter("ch03", mode, fixtures, ch03_local.evaluate_case)
            self.assertEqual(report["mismatches"], [])
            for row in report["rows"]:
                if row["variant"] != "naive":
                    self.assertEqual(row["metrics"]["remote_sends"], 0)


if __name__ == "__main__":
    unittest.main()
