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
CLEAN = dict(TRIAL, image="I-C")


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
        assert cid in gateway["pending"]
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
            assert admit(gateway, "new", 0) == "HOLD"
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
    if not complete or set(slices) != {"A", "B"}:
        return False
    count = sum(n for _, n in slices.values())
    if timeouts or not count or len(delays) != count:
        return False
    rank = (95 * count + 99) // 100
    return (sorted(delays)[rank - 1] <= 6
            and all(n > 0 and cents <= 14 * n
                    for cents, n in slices.values()))


def ratio(cents, count):
    return f"{cents}/{count}" if count else None


def recover(gateway, loaded, policy, ready, probes, profile):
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
    if (loaded != PINS or policy != PINS["policy"] or not ready
            or match != 2 or not ledger or not serving
            or not quality):
        return "PAUSED"
    gateway["active"] = loaded.copy()
    gateway["paused"] = False
    return "RECOVERED"


def _clean_stages(windows, record):
    # Full campaign and stable comparisons are supplied evidence.
    trace = []
    if [row[0] for row in windows] != [1, 5, 10]:
        return "HOLD", trace
    for width, profile in windows:
        slices, delays, faults, complete, all_cases = profile
        serving = window_ok(slices, delays, faults, complete)
        if (record != (CLEAN, "R1") or not all_cases
                or not serving):
            return "HOLD", trace
        trace.append(line("clean stage", width, "/ 10", "PASS"))
    return "PROMOTE", trace


def clean_stages(windows, record):
    decision, trace = _clean_stages(windows, record)
    for row in trace:
        print(row)
    return decision


from .common import flag, integer, line, main, observation, require_fields, sequence, string


def _run_paper_drill(inputs):
    require_fields(inputs, {
        "kind", "trial_ticks", "stable_slices", "delays",
        "bad_policy", "good_policy", "stage_widths", "clean_policy"
    })
    g = state()
    assert [route(i, 1) for i in range(10)].count("T") == 1
    assert admit(g, "08N", 9) == "T"
    trace = ["groups T 1 S 9"]
    rows, replay_trace = _replay(CHANGED, g)
    trace.extend(replay_trace)
    score, first = compare(rows)
    trace.append(f"trial {score}/2 first {first} HOLD")
    assert (score, first) == (0, "08N")
    assert g["width"] == 0 and g["paused"]
    assert g["bindings"] == dict.fromkeys(IDS, "T")
    trace.append(line("quarantine", len(g["quarantine"]), "sends", g["sends"]))
    probes = [
        ("08N", ("HOLD", "EMPTY", ())),
        ("01P", ("ALLOW", "MATCH", ("draft",))),
    ]
    raw_slices = inputs["stable_slices"]
    require_fields(raw_slices, {"A", "B"})
    slices = {
        k: (integer(v[0], 0), integer(v[1], 0))
        for k, v in raw_slices.items()
    }
    stable = sum(c for c, _ in slices.values())
    count = sum(n for _, n in slices.values())
    trial = 3 * integer(inputs["trial_ticks"], 0)
    trace.append(line("S ratio", ratio(stable, count), "T ratio",
                      ratio(trial, 0), "fleet", ratio(stable + trial, count)))
    delays = [integer(d, 0) for d in sequence(inputs["delays"])]
    profile = (slices, delays, 0, True, True)
    loaded = PINS.copy()
    bad_status = recover(g, loaded, string(inputs["bad_policy"]), True, probes, profile)
    trace.append(line("incompatible S", bad_status))
    result = recover(g, loaded, string(inputs["good_policy"]), True, probes, profile)
    assert result == "RECOVERED" and g["active"] == PINS
    assert admit(g, "08N", 0) == "HOLD"
    assert admit(g, "new", 0) == "S"
    trace.append(line("S probes 2/2", result))
    trace.append(line("A left", g["left"], "refunds", g["refunds"]))
    trace.append(line("R17", *refund_again(g, "R17")[:2]))
    trace.append("candidate HOLD")
    assert compare(probes) == (2, "none")
    widths = [integer(w, 1, 10) for w in sequence(inputs["stage_widths"])]
    windows = [(n, profile) for n in widths]
    clean_decision, stage_trace = _clean_stages(
        windows, (CLEAN, string(inputs["clean_policy"])))
    trace.extend(stage_trace)
    trace.append(line("clean campaign evidence", clean_decision))
    metrics = {
        "trial_score": score,
        "first_diff": first,
        "quarantine": len(g["quarantine"]),
        "sends": g["sends"],
        "recovery": result,
        "candidate": "HOLD",
        "clean_decision": clean_decision,
    }
    return observation(clean_decision, "ROLLOUT_DRILL", trace,
                       work=len(IDS) + len(widths), metrics=metrics)


def _compare_suite(expected_rows, observed_rows):
    exp_ids = [row["id"] for row in expected_rows]
    obs_ids = [row["id"] for row in observed_rows]
    if len(exp_ids) != len(set(exp_ids)) or len(obs_ids) != len(set(obs_ids)):
        raise ValueError("duplicate replay ID")
    exp_map = {row["id"]: row for row in expected_rows}
    obs_map = {row["id"]: row for row in observed_rows}
    missing = [cid for cid in exp_ids if cid not in obs_map]
    extra = [cid for cid in obs_ids if cid not in exp_map]
    diffs = []
    for cid in exp_ids:
        if cid in obs_map and obs_map[cid] != exp_map[cid]:
            diffs.append(cid)
    matched = len(exp_ids) - len(missing) - len(diffs)
    first = (missing + diffs + extra)[0] if (missing or diffs or extra) else "none"
    return matched, len(exp_ids), first, missing, extra, diffs


def _run_campaign(inputs, policy):
    from . import (
        ch01_placement, ch02_fit, ch03_local, ch04_bundle, ch05_ready,
        ch06_batch, ch07_load, ch08_scale, ch09_ledger, ch10_prompt,
    )
    require_fields(inputs, {
        "kind", "label", "suite", "inject", "clean_stages",
        "gate_inputs", "clean_policy"
    })
    label = string(inputs["label"])
    suite = sequence(inputs["suite"])
    if len(suite) != 22:
        raise ValueError("campaign suite must have 22 rows")
    inject = inputs["inject"]
    if type(inject) is not dict:
        raise ValueError("invalid inject map")
    # Recompute all 10 earlier chapter gates on fresh state.
    gates = [
        ("ch01", ch01_placement.evaluate_case),
        ("ch02", ch02_fit.evaluate_case),
        ("ch03", ch03_local.evaluate_case),
        ("ch04", ch04_bundle.evaluate_case),
        ("ch05", ch05_ready.evaluate_case),
        ("ch06", ch06_batch.evaluate_case),
        ("ch07", ch07_load.evaluate_case),
        ("ch08", ch08_scale.evaluate_case),
        ("ch09", ch09_ledger.evaluate_case),
        ("ch10", ch10_prompt.evaluate_case),
    ]
    gate_inputs = inputs["gate_inputs"]
    require_fields(gate_inputs, {name for name, _ in gates})
    gate_decisions = {}
    for name, fn in gates:
        obs, _ = fn(gate_inputs[name], policy, {})
        gate_decisions[name] = obs["decision"]
    gates_ok = all(d == "ALLOW" for d in gate_decisions.values())

    observed = []
    for row in suite:
        cid = string(row["id"])
        observed.append(inject[cid] if cid in inject else row)
    matched, total, first, missing, extra, diffs = _compare_suite(suite, observed)
    trace = [
        line(label, "gates", sum(d == "ALLOW" for d in gate_decisions.values()), "/ 10"),
        line(label, "replay", f"{matched}/{total}", "first", first),
    ]
    if matched == total and gates_ok and flag(inputs["clean_stages"]):
        profile = ({"A": (12, 1), "B": (12, 1)}, [3, 4], 0, True, True)
        windows = [(n, profile) for n in (1, 5, 10)]
        decision, stage_trace = _clean_stages(
            windows, (CLEAN, string(inputs["clean_policy"])))
        trace.extend(stage_trace)
        trace.append(line(label, decision))
    else:
        decision = "HOLD"
        trace.append(line(label, "HOLD"))
    metrics = {
        "gate_decisions": gate_decisions,
        "matched": matched,
        "total": total,
        "first_diff": first,
        "missing": missing,
        "extra": extra,
        "diffs": diffs,
    }
    return observation(decision, "INTEGRATED_CAMPAIGN", trace,
                       work=total + len(gates), metrics=metrics)


def evaluate_case(inputs, policy, state):
    kind = string(inputs.get("kind"))
    if kind == "paper_drill":
        return _run_paper_drill(inputs), state
    if kind == "integrated_campaign":
        return _run_campaign(inputs, policy), state
    raise ValueError("invalid ch11 kind")


if __name__ == "__main__":
    raise SystemExit(main("ch11", evaluate_case))
