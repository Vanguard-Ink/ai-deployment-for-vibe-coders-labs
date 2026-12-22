"""Chapter 9 offline simulation (adapted from the manuscript)."""

END, RATE, LIMIT = 6, 3, 14
OWNER = {"R0": "A", "R1": "B"}
ASSIGNED = {
    "A": ("A", "internal", 0, 0),
    "B": ("B", "internal", 0, 0),
    "C": ("B", "external", 1, 1),
    "D": ("A", "internal", 1, 2),
}
METER = [(rid, t, "busy" if t < 4 else "idle")
         for rid in OWNER for t in range(END)]
TERMINALS = [
    ("A", 2, "reply"), ("B", 4, "reply"),
    ("C", 3, "reply"), ("D", 4, "reject"),
]
FEES = [("C", 1, 4)]


def exact(rows, expected, name, key_size):
    # Validate key types before constructing a set: True == 1.
    for row in rows:
        if (type(row) not in (list, tuple) or len(row) != 3
                or type(row[0]) is not str or not row[0]
                or (key_size == 2 and type(row[1]) is not int)):
            raise ValueError("invalid " + name + " key")
    keys = [tuple(row[:key_size]) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate " + name)
    if set(keys) != expected:
        raise ValueError("incomplete " + name)


def ratio(cents, count):
    return f"{cents}/{count}" if count else None


def passes(cents, count):
    if (type(cents) is not int or cents < 0
            or type(count) is not int or count < 0):
        raise ValueError("invalid ratio")
    return count > 0 and cents <= LIMIT * count


def _evaluate(meter, terminals, fees):
    trace = []
    try:
        roster = {(rid, t) for rid in OWNER for t in range(END)}
        exact(meter, roster, "meter", 2)
        expected = {(rid,) for rid in ASSIGNED}
        exact(terminals, expected, "terminal", 1)
        external = {(rid, 1) for rid, row in ASSIGNED.items()
                    if row[1] == "external"}
        exact(fees, external, "fee", 2)
    except ValueError as error:
        trace.append(line("HOLD", error, "ratio", None))
        return "HOLD", str(error).upper().replace(" ", "_"), trace, {
            "total_cents": None, "checked": 0, "ratio": None
        }
    cents = dict(A=0, B=0)
    counts = dict(A=0, B=0)
    tenant_delays = dict(A=[], B=[])
    busy = 0
    for rid, t, state in meter:
        if type(state) is not str or state not in ("busy", "idle"):
            raise ValueError("invalid meter state")
        busy += state == "busy"
        cents[OWNER[rid]] += RATE
    for rid, attempt, charge in fees:
        if type(charge) is not int or charge < 0:
            raise ValueError("invalid fee charge")
        cents[ASSIGNED[rid][0]] += charge
    delays, waits = [], []
    for rid, end, result in terminals:
        tenant, route, arrival, start = ASSIGNED[rid]
        if type(end) is not int or not (arrival <= start <= end < END):
            raise ValueError("invalid terminal tick")
        if type(result) is not str or result not in ("reply", "reject"):
            raise ValueError("invalid terminal result")
        waits.append(start - arrival)
        if result == "reply":
            counts[tenant] += 1
            delays.append(end - arrival)
            tenant_delays[tenant].append(end - arrival)
    total, count = sum(cents.values()), sum(counts.values())
    ordered = sorted(delays)
    rank = (95 * count + 99) // 100
    tail = ordered[rank - 1] if count else None
    trace.append(line("busy", busy, "idle", len(meter) - busy))
    trace.append(line("offered", len(ASSIGNED), "checked", count,
                      "rejected", len(ASSIGNED) - count))
    trace.append(line("max wait", max(waits), "p95", tail))
    fleet = passes(total, count)
    trace.append(line("fleet", total, "ratio", ratio(total, count), fleet))
    allowed = fleet
    tenant_ratios = {}
    for tenant in cents:
        ok = passes(cents[tenant], counts[tenant])
        tenant_ratios[tenant] = ratio(cents[tenant], counts[tenant])
        trace.append(line(tenant, tenant_ratios[tenant], ok))
        allowed = allowed and ok
    if not count:
        trace.append("undefined: zero checked deliveries")
    decision = "ALLOW" if allowed else "HOLD"
    trace.append(decision)
    metrics = {
        "busy_ticks": busy,
        "idle_ticks": len(meter) - busy,
        "offered": len(ASSIGNED),
        "checked": count,
        "rejected": len(ASSIGNED) - count,
        "max_wait": max(waits),
        "p95_ticks": tail,
        "total_cents": total,
        "fleet_ratio": ratio(total, count),
        "tenant_ratios": tenant_ratios,
        "tenant_cents": cents,
        "tenant_checked": counts,
        "tenant_delays": tenant_delays,
    }
    reason = "LEDGER_OK" if allowed else ("ZERO_DELIVERIES" if not count else "CEILING_EXCEEDED")
    return decision, reason, trace, metrics


def evaluate(meter, terminals, fees):
    decision, _, trace, _ = _evaluate(meter, terminals, fees)
    for row in trace:
        print(row)
    return decision


from .common import line, main, observation, require_fields, sequence, string


def evaluate_case(inputs, policy, state):
    require_fields(inputs, {"label", "meter", "terminals", "fees"})
    label = string(inputs["label"])
    meter = [tuple(row) for row in sequence(inputs["meter"])]
    terminals = [tuple(row) for row in sequence(inputs["terminals"])]
    fees = [tuple(row) for row in sequence(inputs["fees"])]
    decision, reason, body, metrics = _evaluate(meter, terminals, fees)
    if state.get("operating", False) and decision == "ALLOW":
        limits = policy["chapters"]["ch09"]
        if (limits != dict(limit_cents=LIMIT, rate_cents=RATE, window_ticks=END)
                or metrics["checked"] != metrics["offered"]):
            decision, reason = "HOLD", "PROFILE_HOLD"
            body[-1] = decision
    trace = [label] + body
    return observation(decision, reason, trace,
                       work=len(terminals), metrics=metrics), state


if __name__ == "__main__":
    raise SystemExit(main("ch09", evaluate_case))
