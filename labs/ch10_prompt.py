"""Chapter 10 offline simulation (adapted from the manuscript)."""

import hashlib
import json


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=True,
                     separators=(",", ":")).encode("utf-8")
    return digest(raw)


SHORT = b"Draft for {tenant}. Context: {evidence}."
REPAIR = (b"Draft for {tenant}. "
          b"Use {evidence} as the sole policy.")
POLICY = "R1"
ASSIGNED = ("08N", "01P", "09H", "09P")
EXPECTED = {
    "08N": ("HOLD", "EMPTY", ()),
    "01P": ("ALLOW", "MATCH", ("draft",)),
    "09H": ("HOLD", "UNSUPPORTED", ()),
    "09P": ("ALLOW", "SUPPORTED",
            ("Refund window: 14 days.",)),
}
SCOPE = [
    ("08N", ("HOLD", "EMPTY", ())),
    ("01P", ("ALLOW", "MATCH", ("draft",))),
]
GATEWAY = ("internal", "R1", 2, 5)


def build(prompt):
    return dict(image=digest(b"image:" + prompt),
                revision="M1", model=digest(b"abc"),
                tokenizer="T1", prompt=digest(prompt),
                settings="max_seq=8", policy=POLICY)


def render(prompt):
    return prompt.decode("utf-8").format(
        tenant="A", evidence="A7: 14 days")


def claim(days, label):
    if label != "PERMITTED":
        return "BLOCK", "RESTRICTED", ()
    if days != 14:
        return "HOLD", "UNSUPPORTED", ()
    return "ALLOW", "SUPPORTED", ("Refund window: 14 days.",)


def observe(days):
    return SCOPE + [
        ("09H", claim(28, "PERMITTED")),
        ("09P", claim(days, "PERMITTED")),
    ]


def compare(rows):
    ids = [cid for cid, _ in rows]
    if len(ids) != len(set(ids)) or set(ids) != set(ASSIGNED):
        return 0, "coverage"
    seen = dict(rows)
    failed = [cid for cid in ASSIGNED
              if seen[cid] != EXPECTED[cid]]
    first = failed[0] if failed else "none"
    return len(ASSIGNED) - len(failed), first


def serving_ok(slices, delays, timeouts, complete, gateway):
    if set(slices) != {"A", "B"} or not delays:
        return False
    total = sum(cents for cents, _ in slices.values())
    count = sum(n for _, n in slices.values())
    tail = sorted(delays)[(95 * len(delays) + 99) // 100 - 1]
    return (complete and gateway and timeouts == 0
            and count == len(delays) and tail <= 6
            and total <= 14 * count
            and all(n > 0 and cents <= 14 * n
                    for cents, n in slices.values()))


def _evaluate(name, prompt, days, ticks, delays,
              gateway=GATEWAY, complete=True):
    manifest = build(prompt)
    bundle = identity(manifest)
    rendered = render(prompt)
    assert "A7: 14 days" in rendered
    rows = observe(days)
    matches, first = compare(rows)
    slices = {t: (3 * ticks, 1) for t in ("A", "B")}
    route, policy, work, allowance = gateway
    permitted = (route == "internal" and policy == POLICY
                 and 0 < work <= allowance)
    serving = serving_ok(slices, delays, 0, complete, permitted)
    trace = []
    for cid, row in rows:
        trace.append(line(cid, row[0], row[1], len(row[2])))
    trace.append(line(name, f"{matches}/4", "first", first))
    trace.append(line("cost", 6 * ticks, "/ 2", "serving", serving))
    if matches != len(ASSIGNED) or not serving:
        trace.append("HOLD")
        record = None
        decision = "HOLD"
    else:
        trace.append("ALLOW trial")
        record = (bundle, POLICY, fixture_id())
        decision = "ALLOW"
    metrics = {
        "bundle_id": bundle,
        "matches": matches,
        "total": len(ASSIGNED),
        "first_diff": first,
        "cost_cents": 6 * ticks,
        "serving": serving,
        "trial_record": list(record) if record else None,
    }
    return record, decision, trace, metrics


def evaluate(name, prompt, days, ticks, delays,
             gateway=GATEWAY, complete=True):
    record, _, trace, _ = _evaluate(
        name, prompt, days, ticks, delays, gateway=gateway, complete=complete)
    for row in trace:
        print(row)
    return record


def fixture_id():
    return identity((ASSIGNED, EXPECTED))


def eligible(prompt, record, current_policy):
    return (current_policy == POLICY
            and record == (identity(build(prompt)), POLICY,
                           fixture_id()))


from .common import flag, integer, line, main, observation, require_fields, sequence, string


def evaluate_case(inputs, policy, state):
    require_fields(inputs, {
        "name", "prompt", "days", "ticks", "delays",
        "gateway", "complete", "checks"
    })
    name = string(inputs["name"])
    prompt = string(inputs["prompt"]).encode("utf-8")
    days = integer(inputs["days"], 1)
    ticks = integer(inputs["ticks"], 1)
    delays = [integer(d, 0) for d in sequence(inputs["delays"])]
    gw = sequence(inputs["gateway"])
    if len(gw) != 4:
        raise ValueError("invalid gateway")
    gateway = (string(gw[0]), string(gw[1]), integer(gw[2], 0), integer(gw[3], 1))
    complete = flag(inputs["complete"])
    record, decision, trace, metrics = _evaluate(
        name, prompt, days, ticks, delays, gateway=gateway, complete=complete)
    check_results = {}
    for chk in sequence(inputs["checks"]):
        require_fields(chk, {"label", "prompt", "policy"})
        clabel = string(chk["label"])
        cprompt = string(chk["prompt"]).encode("utf-8")
        cpolicy = string(chk["policy"])
        ok = eligible(cprompt, record, cpolicy)
        check_results[clabel] = ok
        trace.append(line(clabel, "ALLOW trial" if ok else "HOLD"))
    metrics["eligibility_checks"] = check_results
    reason = "TRIAL_ELIGIBLE" if decision == "ALLOW" else "PIPELINE_HOLD"
    return observation(decision, reason, trace,
                       route=gateway[0],
                       effects=["trial_record"] if record else [],
                       work=len(ASSIGNED), metrics=metrics), state


if __name__ == "__main__":
    raise SystemExit(main("ch10", evaluate_case))
