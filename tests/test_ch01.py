"""Regression tests for Chapter 1 placement lab."""

import unittest

from labs import ch01_placement, common


class TestCh01Placement(unittest.TestCase):
    def test_restricted_selects_internal(self):
        result = ch01_placement.choose([ch01_placement.API, ch01_placement.INTERNAL], True)
        self.assertEqual(result, ("ALLOW", "internal", 5, 1))

    def test_cleared_allows_repaired_external(self):
        repaired = dict(ch01_placement.API, bound=True, evidence=True)
        result = ch01_placement.choose([repaired, ch01_placement.INTERNAL], False)
        self.assertEqual(result, ("ALLOW", "api", 2, 1))

    def test_unavailable_holds_zero_dispatch(self):
        result = ch01_placement.choose([ch01_placement.API], True)
        self.assertEqual(result, ("HOLD", "-", 0, 0))

    def test_price_tie_breaks_by_route_id(self):
        a = dict(ch01_placement.INTERNAL, id="internal-a", cents=5)
        b = dict(ch01_placement.INTERNAL, id="internal-b", cents=5)
        self.assertEqual(ch01_placement.choose([b, a], True), ("ALLOW", "internal-a", 5, 1))

    def test_rejects_boolean_price_and_duplicate_ids(self):
        bad_price = dict(ch01_placement.INTERNAL, cents=True)
        with self.assertRaises(ValueError):
            ch01_placement.choose([bad_price], True)
        with self.assertRaises(ValueError):
            ch01_placement.choose([ch01_placement.INTERNAL, ch01_placement.INTERNAL], True)

    def test_operating_gate_rejects_demo_and_cleared_route(self):
        policy = {"context": {"tenant": "A", "order": "O17"}}
        routes = [ch01_placement.API, ch01_placement.INTERNAL]
        context = {"operating": True}
        candidate = dict(label="restricted", restricted=True, routes=routes)
        result, _ = ch01_placement.evaluate_case(candidate, policy, context)
        self.assertEqual((result["route"], result["metrics"]["scope"]), ("internal", "A/O17"))
        for changed in (dict(candidate, label="naive"),
                        dict(candidate, restricted=False)):
            with self.subTest(changed=changed):
                result, _ = ch01_placement.evaluate_case(changed, policy, context)
                self.assertEqual(result["decision"], "HOLD")
                self.assertEqual(result["effects"], [])

    def test_paper_and_campaign_reports(self):
        fixtures = common.load_fixtures()
        for mode in ("paper", "campaign"):
            report = common.run_chapter("ch01", mode, fixtures, ch01_placement.evaluate_case)
            self.assertEqual(report["mismatches"], [])
            self.assertEqual(report["decision"], "ALLOW")


if __name__ == "__main__":
    unittest.main()
