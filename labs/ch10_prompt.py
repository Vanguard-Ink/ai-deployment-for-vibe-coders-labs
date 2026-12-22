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
GATEWAY = ("internal", "R1", 2, 5)


def build(prompt, revision=POLICY, adapter="repaired"):
    image = b"image:" + prompt + b":" + adapter.encode("utf-8")
    return dict(image=digest(image),
                revision="M1", model=digest(b"abc"),
                tokenizer="T1", prompt=digest(prompt),
                settings="max_seq=8", policy=revision)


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
    # The empty catalog excludes both foreign and quarantined rows.
    catalog = [("B", "approved"), ("A", "quarantined")]
    eligible_rows = [row for row in catalog
                     if row == ("A", "approved")]
    retrieval = ("ALLOW", "ELIGIBLE", ("A7",)) if eligible_rows else (
        "HOLD", "EMPTY", ())
    scope, proposal = ("A", "O17", "draft"), ("A", "O17", "draft")
    authority = ("ALLOW", "MATCH", ("draft",)) if scope == proposal else (
        "BLOCK", "NO_SCOPE", ())
    return [("08N", retrieval), ("01P", authority),
            ("09H", claim(28, "PERMITTED")),
            ("09P", claim(days, "PERMITTED"))]


def compare(rows):
    ids = [cid for cid, _ in rows]
    if len(ids) != len(set(ids)) or set(ids) != set(ASSIGNED):
        return 0, "coverage"
    seen = dict(rows)
    failed = [cid for cid in ASSIGNED
              if seen[cid] != EXPECTED[cid]]
    first = failed[0] if failed else "none"
    return len(ASSIGNED) - len(failed), first


def serving_ok(slices, delays, timeouts, complete, gateway,
               limit=14, max_p95=6):
    if set(slices) != {"A", "B"} or not complete or not gateway:
        return False
    if type(timeouts) is not int or timeouts != 0:
        return False
    # Delay evidence is assigned to tenants in A, B order.
    offset = 0
    for tenant in ("A", "B"):
        cents, count = slices[tenant]
        if (type(cents) is not int or cents < 0
                or type(count) is not int or count <= 0
                or cents > limit * count):
            return False
        values = delays[offset:offset + count]
        if len(values) != count or any(type(d) is not int or d < 0
                                       for d in values):
            return False
        rank = (95 * count + 99) // 100
        if sorted(values)[rank - 1] > max_p95:
            return False
        offset += count
    return offset == len(delays)


def _evaluate(name, prompt, days, ticks, delays,
              gateway=GATEWAY, complete=True, current_policy=POLICY,
              binding=None, limit=14, max_p95=6, adapter="repaired",
              scope_rows=None):
    manifest = build(prompt, gateway[1], adapter)
    bundle = identity(manifest)
    rendered = render(prompt)
    if "{evidence}" not in prompt.decode("utf-8") or "A7: 14 days" not in rendered:
        raise ValueError("missing prompt evidence")
    rows = observe(days)
    if scope_rows is not None:
        rows = scope_rows + rows[2:]
    matches, first = compare(rows)
    slices = {t: (3 * ticks, 1) for t in ("A", "B")}
    route, policy, work, allowance = gateway
    permitted = (route == "internal" and policy == current_policy
                 and 0 < work <= allowance)
    serving = serving_ok(slices, delays, 0, complete, permitted, limit, max_p95)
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
        record = (bundle, current_policy, fixture_id(),
                  identity(binding) if binding is not None else
                  identity((limit, max_p95, gateway, ticks, delays)))
        decision = "ALLOW"
    metrics = {
        "bundle_id": bundle,
        "manifest": manifest,
        "quality_rows": rows,
        "subject": name,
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


def eligible(prompt, record, current_policy, binding=None,
             gateway=GATEWAY, ticks=4, delays=(3, 4), limit=14, max_p95=6,
             adapter="repaired"):
    if binding is None:
        binding = (limit, max_p95, gateway, ticks, delays)
    return (record is not None and gateway[1] == current_policy
            and tuple(record) == (identity(build(prompt, current_policy, adapter)),
                                  current_policy, fixture_id(), identity(binding)))



from .common import flag, integer, line, main, observation, require_fields, sequence, string


def evaluate_case(inputs, policy, state):
    fields = {"name", "prompt", "days", "ticks", "delays",
              "gateway", "complete", "checks"}
    if state.get("operating"):
        fields.update({"adapter", "scope_changes"})
    require_fields(inputs, fields)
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
    limits = policy["chapters"]["ch10"]
    current = policy["revision"]
    binding = state.get("release_binding")
    adapter = string(inputs.get("adapter", "repaired"))
    scope_rows = None
    if state.get("operating"):
        # Direct staging probes use the same bound image but the trusted
        # staging endpoint. Rollout gateway adapters are exercised separately.
        from .security import observe as run_security
        cases = [case for case in state["security_cases"]
                 if case["label"] in ("08N", "01P")]
        actual = run_security(cases, policy["security"], "repaired",
                              inputs["scope_changes"])
        scope_rows = [(row["id"], (row["decision"], row["reason"],
                                  tuple(row["effects"]))) for row in actual]
    record, decision, trace, metrics = _evaluate(
        name, prompt, days, ticks, delays, gateway=gateway, complete=complete,
        current_policy=current, binding=binding,
        limit=limits["limit_cents"], max_p95=limits["max_p95_ticks"], adapter=adapter, scope_rows=scope_rows)
    if limits["policy"] != current and record is not None:
        record, decision = None, "HOLD"
        trace[-1] = "HOLD"
        metrics["trial_record"] = None
    check_results = {}
    for chk in sequence(inputs["checks"]):
        require_fields(chk, {"label", "prompt", "policy"})
        clabel = string(chk["label"])
        cprompt = string(chk["prompt"]).encode("utf-8")
        cpolicy = string(chk["policy"])
        ok = eligible(cprompt, record, cpolicy, binding, gateway, ticks, delays,
                      limits["limit_cents"], limits["max_p95_ticks"], adapter)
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
