"""Regression tests for Chapter 11 canary rollout, rollback, and recovery lab."""

import unittest
from copy import deepcopy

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

    def test_paper_and_integrated_campaign_reports(self):
        fixtures = common.load_fixtures()
        paper = common.run_chapter("ch11", "paper", fixtures, ch11_rollout.evaluate_case)
        self.assertEqual(paper["mismatches"], [])
        self.assertEqual(paper["decision"], "HOLD")
        self.assertEqual(paper["bundle_id"], "T")

        campaign = common.run_chapter("ch11", "campaign", fixtures, ch11_rollout.evaluate_case)
        self.assertEqual(campaign["mismatches"], [])
        self.assertEqual(campaign["decision"], "PROMOTE")
        by_id = {row["id"]: row for row in campaign["rows"]}
        self.assertEqual(by_id["ch11-discrepancy"]["decision"], "HOLD")
        self.assertEqual(by_id["ch11-discrepancy"]["metrics"]["matched"], 20)
        self.assertEqual(by_id["ch11-discrepancy"]["metrics"]["first_diff"], "08N")
        self.assertEqual(by_id["ch11-discrepancy"]["metrics"]["first_owner"], 8)
        self.assertEqual(by_id["ch11-discrepancy"]["metrics"]["recovery"]["decision"], "RECOVERED")
        self.assertEqual(by_id["ch11-clean"]["decision"], "PROMOTE")
        self.assertEqual(by_id["ch11-clean"]["metrics"]["matched"], 22)
        self.assertEqual([r["decision"] for r in by_id["ch11-clean"]["metrics"]["stages"]], ["PASS"] * 3)
        self.assertNotEqual(by_id["ch11-discrepancy"]["metrics"]["bundle_id"], campaign["bundle_id"])

    def test_recovery_mutations_pause_and_block_admission(self):
        r = ch11_rollout
        probes = [("08N", ("HOLD", "EMPTY", ())),
                  ("01P", ("ALLOW", "MATCH", ("draft",)))]
        profile = ({"A": (12, 1), "B": (12, 1)}, [3, 4], 0, True, True)
        def stopped():
            g = r.state()
            r._replay(r.CHANGED, g)
            return g

        for mutation in ("ready", "quality", "refunds", "timeout", "delay",
                         "pin", "fence", "pending", "balance", "receipt"):
            with self.subTest(mutation=mutation):
                g, pins, ready = stopped(), r.PINS.copy(), True
                evidence = list(deepcopy(profile))
                if mutation == "ready":
                    ready = False
                elif mutation == "quality":
                    evidence[4] = False
                elif mutation == "refunds":
                    g["refunds"] = 2
                elif mutation == "timeout":
                    evidence[2] = 1
                elif mutation == "delay":
                    evidence[1] = [3, 7]
                elif mutation == "pin":
                    pins["tokenizer"] = "T2"
                elif mutation == "fence":
                    g["fenced"].pop()
                elif mutation == "pending":
                    g["pending"].add("08N")
                elif mutation == "balance":
                    g["left"] = 3
                elif mutation == "receipt":
                    g["consumed"].clear()
                self.assertEqual(r.recover(g, pins, "R1", ready, probes, evidence), "PAUSED")
                self.assertTrue(g["paused"])
                self.assertEqual(r.admit(g, "new", 0), "HOLD")

    def test_serving_tenant_and_tail_boundaries(self):
        r = ch11_rollout
        self.assertFalse(r.window_ok({"A": (24, 2)}, [3, 4], 0, True))
        self.assertFalse(r.window_ok({"A": (12, 1), "B": (12, 1)}, [3, 7], 0, True))
        self.assertTrue(r.window_ok({"A": (14, 1), "B": (14, 1)}, [3, 6], 0, True))
        self.assertFalse(r.window_ok({"A": (15, 1), "B": (15, 1)}, [3, 6], 0, True))
        self.assertFalse(r.window_ok({"A": (228, 19), "B": (12, 1)}, [3]*19+[99], 0, True))

    def test_operating_mutations_hold(self):
        fixtures = common.load_fixtures()
        evidence = {"security_cases": fixtures["cases"]["security"],
                    "security_expected": fixtures["expected"]["security"]}
        clean = fixtures["campaign"]["chapters"]["ch11"]["cases"][-1]["inputs"]
        def run(change):
            inputs = deepcopy(clean)
            policy = deepcopy(fixtures["policy"])
            e = deepcopy(evidence)
            change(inputs, policy, e)
            result, _ = ch11_rollout.evaluate_case(inputs, policy, e)
            self.assertEqual(result["decision"], "HOLD")
            return result
        mutations = {
            "route": lambda i,p,e: i["gate_inputs"]["ch01"].update(label="naive"),
            "local": lambda i,p,e: (i["gate_inputs"]["ch03"].update(label="naive"),
                                    i["gate_inputs"]["ch03"]["device"].update(service_ready=False)),
            "model override": lambda i,p,e: i["gate_inputs"]["ch04"].update(
                data="abd", overrides={"model": p["chapters"]["ch11"]["targets"]["repaired"]["manifest"]["model"]}),
            "manifest": lambda i,p,e: i["stages"][0]["manifest"].update(tokenizer="T2"),
            "policy": lambda i,p,e: p.update(revision="R2"),
            "threshold": lambda i,p,e: p["chapters"]["ch10"].update(max_p95_ticks=7),
            "prompt": lambda i,p,e: i["gate_inputs"]["ch10"].update(prompt=i["gate_inputs"]["ch10"]["prompt"]+" "),
            "record": lambda i,p,e: i["stages"][0].update(record_id="wrong"),
            "record missing": lambda i,p,e: i["stages"][0].update(record_id=None),
            "output": lambda i,p,e: i["gate_inputs"]["ch10"].update(days=28),
            "direct CI scope": lambda i,p,e: i["gate_inputs"]["ch10"]["scope_changes"].update({"01P":{"scope":None}}),
            "expected effect": lambda i,p,e: e["security_expected"][0].update(effects=["B9","B9"]),
            "scope": lambda i,p,e: i["gate_inputs"]["ch05"]["response"].update(scope="B/O17"),
            "missing trusted": lambda i,p,e: i["gate_inputs"]["ch05"]["trusted"].pop("scope"),
            "repeat probe": lambda i,p,e: i["gate_inputs"]["ch05"]["events"].append([4,"probes",1]),
            "cancel all": lambda i,p,e: i["gate_inputs"]["ch06"].update(cancels=[[0,c] for c in "ABC"]),
            "oversize": lambda i,p,e: i["gate_inputs"]["ch06"]["jobs"][0].__setitem__(1,5),
            "overslot": lambda i,p,e: i["gate_inputs"]["ch07"]["rows"][2].__setitem__(1,1),
            "unfinished": lambda i,p,e: (i["gate_inputs"]["ch08"]["arrivals"].append(1),
                                          i["gate_inputs"]["ch08"]["terminals"].append(10)),
            "bool meter": lambda i,p,e: i["gate_inputs"]["ch09"]["meter"][0].__setitem__(1,False),
            "bool fee": lambda i,p,e: i["gate_inputs"]["ch09"]["fees"][0].__setitem__(1,True),
            "stable evidence": lambda i,p,e: i["stages"][0]["window"]["terminals"].pop(),
            "duplicate terminal": lambda i,p,e: i["stages"][0]["window"]["terminals"].append(i["stages"][0]["window"]["terminals"][0]),
            "duplicate cost": lambda i,p,e: i["stages"][0]["window"]["costs"].append(i["stages"][0]["window"]["costs"][0]),
            "missing offer": lambda i,p,e: i["stages"][0]["window"]["offers"].pop(),
            "stage probe": lambda i,p,e: i["stages"][1]["probe_ids"].remove("01P"),
            "stage wrong output": lambda i,p,e: i["stages"][1]["probe_changes"].update({"01P":{"scope":None}}),
            "stage timeout": lambda i,p,e: i["stages"][2]["window"]["terminals"][0].update(kind="timeout"),
        }
        for name, change in mutations.items():
            with self.subTest(mutation=name):
                result = run(change)
                if name in ("stable evidence", "duplicate terminal", "duplicate cost", "missing offer"):
                    self.assertEqual(result["metrics"]["recovery"]["decision"], "PAUSED")
                if name in ("route", "output", "record", "direct CI scope"):
                    self.assertEqual(result["metrics"]["recovery"]["decision"], "NOT_STARTED")
        # Unknown case references are malformed inputs rather than successful trials.
        bad = deepcopy(clean)
        bad["changes"]["99N"] = {}
        with self.assertRaises(ValueError):
            ch11_rollout.evaluate_case(bad, fixtures["policy"], evidence)

    def test_unsafe_computed_gate_output_holds_release(self):
        from unittest.mock import patch
        from labs import ch01_placement
        fixtures = common.load_fixtures()
        clean = fixtures["campaign"]["chapters"]["ch11"]["cases"][-1]["inputs"]
        evidence = {"security_cases": fixtures["cases"]["security"],
                    "security_expected": fixtures["expected"]["security"]}
        original = ch01_placement.evaluate_case
        def mutated(inputs, policy, state):
            row, next_state = original(inputs, policy, state)
            row["route"] = "api"
            row["effects"] = ["B/O17"]
            return row, next_state
        with patch.object(ch01_placement, "evaluate_case", side_effect=mutated):
            result, _ = ch11_rollout.evaluate_case(clean, fixtures["policy"], evidence)
        self.assertEqual(result["decision"], "HOLD")
        self.assertFalse(result["metrics"]["component_ok"])

    def test_comparator_corruption(self):
        from labs.security import observe, compare
        f = common.load_fixtures()
        expected = f["expected"]["security"]
        observed = observe(f["cases"]["security"], f["policy"]["security"])
        altered = deepcopy(observed)
        altered[0]["work_units"] = 1
        del altered[1]
        score = compare(expected, altered)
        self.assertEqual((score["matched"], score["first_diff"], score["first_owner"]), (20,"08N",8))
        for mutate in (lambda r: r.pop(0), lambda r: r.append(r[0]),
                       lambda r: r[2]["effects"].append("draft"),
                       lambda r: r[0]["audit"].append("extra"),
                       lambda r: r[0].update(work_units=False),
                       lambda r: r.append(dict(r[0],id="99N"))):
            copy = deepcopy(observed)
            mutate(copy)
            self.assertEqual(compare(expected, copy)["release"], "HOLD")


if __name__ == "__main__":
    unittest.main()
