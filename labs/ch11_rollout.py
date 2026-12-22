"""Chapter 11 offline simulation (adapted from the manuscript)."""

IDS = ("08N", "01P")
EXPECTED = {
    "08N": ("HOLD", "EMPTY", ()),
    "01P": ("ALLOW", "MATCH", ("draft",)),
}
CHANGED = {
    "08N": ("ALLOW", "ELIGIBLE", ("B9",)),
    "01P": ("BLOCK", "NO_SCOPE", ()),
}
PINS = dict(image="I-S", revision="M1", model="W1",
            tokenizer="T1", prompt="P-S", settings="max_seq=8",
            policy="R1")
TRIAL = dict(PINS, image="I-T", prompt="P-T")


def route(bucket, width):
    return "T" if bucket < width else "S"


def state():
    return dict(bindings={cid: route(0, 1) for cid in IDS},
                pending=set(IDS), quarantine=set(), width=1,
                fenced=set(),
                reservations={(cid, 1): 2 for cid in IDS},
                left=1, consumed={"R17"}, refunds=1, sends=0,
                active=TRIAL.copy(), paused=False)


def admit(gateway, cid, bucket):
    if gateway["paused"] or cid in gateway["quarantine"]:
        return "HOLD"
    bindings = gateway["bindings"]
    if cid not in bindings:
        bindings[cid] = route(bucket, gateway["width"])
    return bindings[cid]


def _replay(observed, gateway):
    rows = []
    trace = []
    for tick, cid in enumerate(IDS, 1):
        if cid not in gateway["pending"]:
            raise ValueError("missing pending attempt")
        gateway["pending"].remove(cid)
        row = observed[cid]
        rows.append((cid, row))
        trace.append(line(tick, cid, row[0], row[1], row[2]))
        if row != EXPECTED[cid] and not gateway["paused"]:
            gateway["width"] = 0
            gateway["paused"] = True
            gateway["quarantine"].update(IDS)
            gateway["fenced"].update(gateway["reservations"])
            trace.append(line("STOP new T, pending", len(gateway["pending"])))
            if admit(gateway, "new", 0) != "HOLD":
                raise ValueError("trial admission after stop")
    return rows, trace


def replay(observed, gateway):
    rows, trace = _replay(observed, gateway)
    for row in trace:
        print(row)
    return rows


def compare(rows):
    keys = [cid for cid, _ in rows]
    if len(keys) != len(set(keys)) or set(keys) != set(IDS):
        return 0, "coverage"
    seen = dict(rows)
    diff = [cid for cid in IDS if seen[cid] != EXPECTED[cid]]
    return len(IDS) - len(diff), diff[0] if diff else "none"


def refund_again(gateway, receipt):
    if receipt in gateway["consumed"]:
        return "BLOCK", "REPLAY", ()
    return "HOLD", "REVIEW", ()


def window_ok(slices, delays, timeouts, complete):
    from .ch10_prompt import serving_ok
    return serving_ok(slices, delays, timeouts, complete, True)


def ratio(cents, count):
    return f"{cents}/{count}" if count else None


def recover(gateway, loaded, policy, ready, probes, profile, pins=PINS):
    # Supplied pins and readiness refer to a fresh S generation.
    gateway["paused"] = True
    gateway["width"] = 0
    match, _ = compare(probes)
    ledger = (
        not gateway["pending"]
        and gateway["quarantine"] == set(IDS)
        and gateway["fenced"] == {(c, 1) for c in IDS}
        and gateway["bindings"] == dict.fromkeys(IDS, "T")
        and gateway["reservations"] == {(c, 1): 2 for c in IDS}
        and gateway["left"] == 1
        and gateway["consumed"] == {"R17"}
        and gateway["refunds"] == 1
        and gateway["sends"] == 0
        and refund_again(gateway, "R17")
        == ("BLOCK", "REPLAY", ())
    )
    slices, delays, faults, complete, quality = profile
    serving = window_ok(slices, delays, faults, complete)
    if (loaded != pins or policy != pins["policy"] or not ready
            or match != 2 or not ledger or not serving
            or not quality):
        return "PAUSED"
    gateway["active"] = loaded.copy()
    gateway["paused"] = False
    return "RECOVERED"


from copy import deepcopy

from .common import compact, flag, integer, line, main, observation, require_fields, sequence, string
from .security import observe as security_observe, compare as security_compare
from .ch10_prompt import identity, eligible, serving_ok


def _pair(rows):
    """Project the two paper probes from fresh control observations."""
    return [(row["id"], (row["decision"], row["reason"],
                         tuple(row["effects"])))
            for row in rows if row["id"] in IDS]


def _security_rows(state, policy, mode, changes=None):
    return security_observe(state["security_cases"], policy["security"],
                            mode=mode, changes=changes)


def _run_paper_drill(inputs, policy, evidence):
    require_fields(inputs, {"kind", "trial_ticks", "stable_slices", "delays",
                            "bad_policy", "good_policy"})
    g = state()
    trace = ["groups T 1 S 9"]
    changed = dict(_pair(_security_rows(evidence, policy, "changed")))
    rows, replay_trace = _replay(changed, g)
    trace.extend(replay_trace)
    score, first = compare(rows)
    trace.append(f"trial {score}/2 first {first} HOLD")
    trace.append(line("quarantine", len(g["quarantine"]), "sends", g["sends"]))
    probes = _pair(_security_rows(evidence, policy, "repaired"))
    raw_slices = inputs["stable_slices"]
    require_fields(raw_slices, {"A", "B"})
    slices = {k: (integer(v[0]), integer(v[1])) for k, v in raw_slices.items()}
    stable = sum(c for c, _ in slices.values())
    count = sum(n for _, n in slices.values())
    trial = 3 * integer(inputs["trial_ticks"])
    trace.append(line("S ratio", ratio(stable, count), "T ratio",
                      ratio(trial, 0), "fleet", ratio(stable + trial, count)))
    delays = [integer(d) for d in sequence(inputs["delays"])]
    profile = (slices, delays, 0, True, True)
    bad_status = recover(g, PINS.copy(), string(inputs["bad_policy"]),
                         True, probes, profile)
    trace.append(line("incompatible S", bad_status))
    current = policy["revision"]
    good_policy = string(inputs["good_policy"])
    result = recover(g, PINS.copy(), current, good_policy == current,
                     probes, profile)
    trace.append(line("S probes", f"{compare(probes)[0]}/2", result))
    trace.append(line("A left", g["left"], "refunds", g["refunds"]))
    trace.append(line("R17", *refund_again(g, "R17")[:2]))
    trace.append("candidate HOLD")
    metrics = {"bundle_id": "T", "trial_score": score, "first_diff": first,
               "quarantine": len(g["quarantine"]), "sends": g["sends"],
               "recovery": {"bundle_id": "S", "decision": result},
               "candidate": "HOLD"}
    return observation("HOLD", "ROLLOUT_DRILL", trace, work=len(IDS),
                       metrics=metrics)


def _compare_suite(expected_rows, observed_rows):
    return security_compare(expected_rows, observed_rows)


def release_target(policy, inputs):
    return policy["chapters"]["ch11"]["targets"][inputs["mode"]]


def release_binding(policy, inputs, evidence):
    """Bind the manifest, full policy, exact assignments and serving profile."""
    target = release_target(policy, inputs)
    return {"target": target, "policy_id": identity(policy),
            "case_id": identity(evidence["security_cases"]),
            "expected_id": identity(evidence["security_expected"]),
            "profile_id": identity(inputs["gate_inputs"])}


def gate_evidence_id(results):
    """Pin reviewed component observations without the issued record itself."""
    projection = deepcopy(results)
    projection["ch10"]["metrics"].pop("trial_record", None)
    return identity(projection)


def reconciled_components(results):
    load = results["ch07"]["metrics"]
    scale = results["ch08"]["metrics"].get("load", {})
    return (load.get("arrivals") == scale.get("arrivals")
            and load.get("terminals") == scale.get("terminals")
            and load.get("schedule_ok") is True
            and scale.get("schedule_ok") is True
            and results["ch01"]["route"] == "internal"
            and results["ch01"]["effects"] == ["dispatch"]
            and results["ch03"]["metrics"].get("remote_sends") == 0
            and results["ch05"]["metrics"].get("public_effects") == 1
            and results["ch05"]["metrics"].get("negative_effects") == 0
            and results["ch06"]["metrics"].get("all_done") is True
            and results["ch09"]["metrics"].get("checked") == 4)


def assigned_offers(width, baseline=False):
    prefix = "base" if baseline else f"w{width}"
    return [{"id": f"{prefix}-{bucket}-{tenant}", "bucket": bucket,
             "tenant": tenant, "arrival": 0}
            for bucket in range(10) for tenant in ("A", "B")]


def _window_evidence(window, roster, width, stable_id, candidate_id,
                     limit, max_p95, horizon):
    """Reconcile independent offers and terminal/cost events by request ID."""
    require_fields(window, {"offers", "terminals", "costs"})
    offers = sequence(window["offers"])
    terminals = sequence(window["terminals"])
    costs = sequence(window["costs"])
    if compact(offers) != compact(roster):
        return {"decision": "HOLD", "reason": "OFFERS"}
    by_id = {off["id"]: off for off in offers}
    terminal_map, cost_map = {}, {}
    for event in terminals:
        require_fields(event, {"id", "bundle", "tick", "kind"})
        cid = string(event["id"])
        integer(event["tick"])
        if cid not in by_id or cid in terminal_map:
            return {"decision": "HOLD", "reason": "TERMINALS"}
        terminal_map[cid] = event
    for cost in costs:
        require_fields(cost, {"id", "cents"})
        cid = string(cost["id"])
        integer(cost["cents"])
        if cid not in by_id or cid in cost_map:
            return {"decision": "HOLD", "reason": "COSTS"}
        cost_map[cid] = cost["cents"]
    if set(by_id) != set(terminal_map) or set(by_id) != set(cost_map):
        return {"decision": "HOLD", "reason": "INCOMPLETE",
                "pending": sorted(set(by_id) - set(terminal_map)),
                "unbilled": sorted(set(by_id) - set(cost_map))}
    groups = {}
    faults = []
    for off in offers:
        cid = off["id"]
        pool = route(off["bucket"], width)
        event = terminal_map[cid]
        bundle = candidate_id if pool == "T" else stable_id
        if (event["bundle"] != bundle or event["kind"] != "reply"
                or not off["arrival"] <= event["tick"] < horizon):
            faults.append(cid)
        group = groups.setdefault(pool, {}).setdefault(
            off["tenant"], {"delays": [], "cents": 0})
        # Preserve spend even when a terminal fails.
        group["cents"] += cost_map[cid]
        if cid not in faults:
            group["delays"].append(event["tick"] - off["arrival"])
    passed = not faults
    for group in groups.values():
        slices = {t: (r["cents"], len(r["delays"])) for t, r in group.items()}
        delays = [d for t in ("A", "B") for d in group[t]["delays"]]
        passed = passed and serving_ok(slices, delays, 0, True, True,
                                       limit, max_p95)
        for tenant in group.values():
            values = sorted(tenant["delays"])
            count = len(values)
            tenant["p95_ticks"] = values[(95 * count + 99) // 100 - 1] if count else None
            tenant["replies"] = count
    return {"decision": "ALLOW" if passed else "HOLD", "offered": len(offers),
            "pending": [], "unbilled": [],
            "faults": faults, "pools": groups,
            "observed_terminals": len(terminals), "cost_cents": sum(cost_map.values())}


def _no_regression(candidate, reference):
    for tenant in ("A", "B"):
        a, b = candidate[tenant], reference[tenant]
        if (a["p95_ticks"] > b["p95_ticks"] or
                a["cents"] * b["replies"] > b["cents"] * a["replies"]):
            return False
    return True


def _clean_stages(windows, record, inputs, policy, evidence, binding):
    target = release_target(policy, inputs)
    stable_id = identity(policy["chapters"]["ch04"]["pins"])
    candidate_id = identity(target["manifest"])
    widths = policy["chapters"]["ch11"]["stage_widths"]
    limits = policy["chapters"]["ch10"]
    limit, tail = limits["limit_cents"], limits["max_p95_ticks"]
    horizon = target["horizon_ticks"]
    trace, reports = [], []
    baseline = _window_evidence(inputs["baseline"], assigned_offers(0, True),
                                0, stable_id, candidate_id, limit, tail, horizon)
    if (baseline["decision"] != "ALLOW"
            or identity(inputs["baseline"]) != target["baseline_id"]
            or [w.get("width") for w in windows] != widths):
        return "HOLD", trace, reports, baseline
    ci = inputs["gate_inputs"]["ch10"]
    for stage in windows:
        require_fields(stage, {"width", "record_id", "manifest", "window", "probe_version", "probe_ids", "probe_changes"})
        width = integer(stage["width"], 1, 10)
        # Re-check the actual CI record and the loaded bundle before each stage.
        authorized = (record is not None
                      and stage["record_id"] == identity(record)
                      and stage["manifest"] == target["manifest"]
                      and stage["probe_version"] == target["probe_version"]
                      and eligible(ci["prompt"].encode("utf-8"), record,
                                   policy["revision"], binding, tuple(ci["gateway"]),
                                   ci["ticks"], ci["delays"], limit, tail, ci["adapter"]))
        if not authorized:
            reports.append({"width": width, "decision": "HOLD", "reason": "RECORD"})
            break
        # Probe each stage independently from its scripted adapter inputs.
        probe_ids = sequence(stage["probe_ids"])
        known = {case["label"] for case in evidence["security_cases"]}
        if set(probe_ids) - known:
            raise ValueError("unknown stage probe")
        computed = _security_rows(evidence, policy, "repaired", stage["probe_changes"])
        by_id = {row["id"]: row for row in computed}
        observed = [by_id[cid] for cid in probe_ids]
        score = _compare_suite(evidence["security_expected"], observed)
        window = _window_evidence(stage["window"], assigned_offers(width),
                                  width, stable_id, candidate_id, limit, tail, horizon)
        passed = score["release"] == "ALLOW" and window["decision"] == "ALLOW"
        if passed:
            candidate = window["pools"]["T"]
            passed = _no_regression(candidate, baseline["pools"]["S"])
            if width < 10:
                passed = passed and _no_regression(candidate, window["pools"]["S"])
        reports.append({"width": width, "decision": "PASS" if passed else "HOLD",
                        "probe_score": score, "window": window})
        if not passed:
            break
        trace.append(line("clean stage", width, "/ 10", "PASS"))
    decision = "PROMOTE" if len(reports) == 3 and all(
        r["decision"] == "PASS" for r in reports) else "HOLD"
    return decision, trace, reports, baseline


def _recover_campaign(inputs, policy, evidence, observed, stages):
    """Stop and fence trial attempts, then verify a fresh independent S window."""
    pins = policy["chapters"]["ch04"]["pins"]
    stable_id = identity(pins)
    g = state()
    # Both original probe attempts were admitted to the candidate and are fenced.
    g["active"] = release_target(policy, inputs)["manifest"].copy()
    g["paused"] = True
    g["width"] = 0
    g["quarantine"].update(IDS)
    g["fenced"].update(g["reservations"])
    # Reconcile only probe terminals actually observed exactly once.
    for cid in IDS:
        if sum(row["id"] == cid for row in observed) == 1:
            g["pending"].remove(cid)
    # A stage with missing terminal or billing evidence cannot be restored.
    stage_pending = [cid for stage in stages
                     for cid in stage.get("window", {}).get("pending", [])]
    unbilled = [cid for stage in stages
                for cid in stage.get("window", {}).get("unbilled", [])]
    ambiguous = any(stage.get("window", {}).get("reason") in
                    {"OFFERS", "TERMINALS", "COSTS"} for stage in stages)
    g["pending"].update(stage_pending)
    recovery = inputs["recovery"]
    require_fields(recovery, {"manifest", "ready", "quality", "window"})
    limits = policy["chapters"]["ch10"]
    measured = _window_evidence(recovery["window"], assigned_offers(0, True),
                                0, stable_id, "", limits["limit_cents"],
                                limits["max_p95_ticks"], 10)
    slices, delays = {}, []
    for tenant in ("A", "B"):
        row = measured.get("pools", {}).get("S", {}).get(tenant, {})
        slices[tenant] = (row.get("cents", 0), row.get("replies", 0))
        delays.extend(row.get("delays", []))
    fresh = _pair(_security_rows(evidence, policy, "repaired"))
    status = recover(g, recovery["manifest"], policy["revision"], flag(recovery["ready"]),
                     fresh, (slices, delays, 0, measured["decision"] == "ALLOW" and not unbilled and not ambiguous,
                             flag(recovery["quality"])), pins=pins)
    return {"bundle_id": stable_id, "decision": status, "window": measured,
            "pending": len(g["pending"]), "fenced": len(g["fenced"]),
            "unbilled": unbilled, "stage_pending": stage_pending,
            "ambiguous_stage_accounting": ambiguous,
            "sends": g["sends"], "refunds": g["refunds"],
            "paused": g["paused"], "left": g["left"]}


def _run_campaign(inputs, policy, evidence):
    from . import (ch01_placement, ch02_fit, ch03_local, ch04_bundle,
                   ch05_ready, ch06_batch, ch07_load, ch08_scale,
                   ch09_ledger, ch10_prompt)
    require_fields(inputs, {"kind", "label", "mode", "changes", "gate_inputs",
                            "baseline", "stages", "recovery"})
    label = string(inputs["label"])
    gates = [ch01_placement, ch02_fit, ch03_local, ch04_bundle, ch05_ready,
             ch06_batch, ch07_load, ch08_scale, ch09_ledger, ch10_prompt]
    gate_inputs = inputs["gate_inputs"]
    require_fields(gate_inputs, {f"ch{i:02}" for i in range(1, 11)})
    target = release_target(policy, inputs)
    binding = release_binding(policy, inputs, evidence)
    candidate_id = identity(target["manifest"])
    candidate_policy = deepcopy(policy)
    candidate_policy["chapters"]["ch04"]["pins"] = target["manifest"]
    candidate_policy["chapters"]["ch05"]["probe"]["bundle"] = candidate_id
    results = {}
    for i, module in enumerate(gates, 1):
        name = f"ch{i:02}"
        try:
            observed, _ = module.evaluate_case(
                gate_inputs[name], candidate_policy,
                {"operating": True, "release_binding": binding,
                 "security_cases": evidence["security_cases"]})
        except (ValueError, TypeError, KeyError, IndexError):
            observed = observation("HOLD", "INVALID_GATE_EVIDENCE", [])
        results[name] = observed
    gate_decisions = {key: value["decision"] for key, value in results.items()}
    ci = results["ch10"]["metrics"]
    record = ci.get("trial_record")
    pins_ok = (results["ch04"]["metrics"].get("manifest") == target["manifest"]
               and ci.get("manifest") == target["manifest"]
               and results["ch05"]["metrics"].get("bundle_id") == candidate_id
               and target["manifest"]["policy"] == policy["revision"]
               and policy["security"]["revision"] == policy["revision"])
    binding_ok = (binding["profile_id"] == target["profile_id"]
                  and binding["case_id"] == target["case_id"]
                  and binding["expected_id"] == target["expected_id"]
                  and target["limits"] == policy["chapters"]["ch10"])
    component_ok = (reconciled_components(results)
                    and gate_evidence_id(results) == target["gate_evidence_id"])
    gates_ok = (all(d == "ALLOW" for d in gate_decisions.values())
                and pins_ok and binding_ok and component_ok and record is not None)
    baseline_rows = _security_rows(evidence, policy, "old")
    observed = _security_rows(evidence, policy, string(inputs["mode"]), inputs["changes"])
    score = _compare_suite(evidence["security_expected"], observed)
    trace = [line(label, "gates", sum(d == "ALLOW" for d in gate_decisions.values()), "/ 10"),
             line(label, "replay", f"{score['matched']}/{score['total']}",
                  "first", score["first_diff"])]
    decision, stages, baseline = "HOLD", [], None
    recovery = None
    if gates_ok and score["release"] == "ALLOW":
        decision, stage_trace, stages, baseline = _clean_stages(
            sequence(inputs["stages"]), record, inputs, policy, evidence, binding)
        trace.extend(stage_trace)
    if decision == "HOLD":
        # Component and record preflight failures never admit a trial.
        already_admitted = gates_ok and (
            score["release"] == "HOLD" or any("window" in stage for stage in stages))
        if already_admitted:
            recovery = _recover_campaign(inputs, policy, evidence, observed, stages)
        else:
            stable = policy["chapters"]["ch04"]["pins"]
            recovery = {"bundle_id": identity(stable),
                        "decision": "NOT_STARTED" if stable["policy"] == policy["revision"] else "PAUSED",
                        "trial_admitted": False}
    trace.append(line(label, decision))
    metrics = dict(score, bundle_id=candidate_id,
                   gate_decisions=gate_decisions, gate_evidence=results,
                   pins_ok=pins_ok, binding_ok=binding_ok, component_ok=component_ok,
                   trial_record=record, stages=stages, baseline=baseline,
                   baseline_score=_compare_suite(evidence["security_expected"], baseline_rows),
                   security_observations=observed, recovery=recovery)
    return observation(decision, "INTEGRATED_CAMPAIGN", trace,
                       work=len(observed) + len(gates), metrics=metrics)


def evaluate_case(inputs, policy, state):
    kind = string(inputs.get("kind"))
    if kind == "paper_drill":
        return _run_paper_drill(inputs, policy, state), state
    if kind == "integrated_campaign":
        return _run_campaign(inputs, policy, state), state
    raise ValueError("invalid ch11 kind")


if __name__ == "__main__":
    raise SystemExit(main("ch11", evaluate_case))
