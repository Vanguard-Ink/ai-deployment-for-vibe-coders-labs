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

    def test_readiness_requires_bound_response_and_replay_exposes_once(self):
        policy = {"chapters": {"ch05": {"probe": ch05_ready.EXPECTED}}}
        trusted = ch05_ready.TRUSTED
        response = dict(trusted, final=True, checked=True)
        events = [[tick, event, 1] for tick, event in enumerate(ch05_ready.ORDER)]
        case = dict(events=events, probe=ch05_ready.PROBE, trusted=trusted,
                    response=response)
        result, next_state = ch05_ready.evaluate_case(
            dict(case, events=events + [[4, "probes", 1]]), policy, {})
        self.assertEqual(result["decision"], "ALLOW")
        self.assertEqual(result["metrics"]["public_effects"], 1)
        self.assertEqual(result["metrics"]["negative_effects"], 0)
        self.assertEqual(result["effects"], ["draft"])
        replay, _ = ch05_ready.evaluate_case(case, policy, next_state)
        self.assertEqual(replay["metrics"]["public_effects"], 0)
        self.assertEqual(replay["decision"], "HOLD")
        without_scope = {key: value for key, value in trusted.items() if key != "scope"}
        for changed in (dict(case, trusted=without_scope,
                             response=dict(response, scope="B/O17")),
                        dict(case, response=dict(response, scope="B/O17")),
                        dict(case, trusted=dict(trusted, scope="B/O17"),
                             response=dict(response, scope="B/O17"))):
            result, _ = ch05_ready.evaluate_case(changed, policy, {"operating": True})
            self.assertEqual(result["decision"], "HOLD")
            self.assertEqual(result["metrics"]["public_effects"], 0)


if __name__ == "__main__":
    unittest.main()
