"""Original Book 06 ch10 budget control for the standalone replay."""

LIMITS = {"A": 5, "B": 3}
CAP = 3
HELD = ("HOLD", "UNSUPPORTED", ())
SENT = ("ALLOW", "SUPPORTED", ("send",))
CASES = (
    ("W1", "A", "RA", 2, HELD),
    ("W2", "A", "RA", 2, HELD),
    ("W3", "A", "RA", 2, HELD),
    ("W4", "B", "RB", 2, SENT),
)


def baseline(cases):
    work = charged = 0
    for _, _, _, units, result in cases:
        work += units
        if result[0] == "ALLOW":
            charged += units
    return work, charged


def attempt(tenant, request, units, result, remaining, counts,
            cap=CAP):
    if tenant not in remaining:
        reason = "NO_TENANT"
    elif type(units) is not int or units <= 0:
        reason = "COST"
    elif counts.get((tenant, request), 0) >= cap:
        reason = "ATTEMPT_CAP"
    elif units > remaining[tenant]:
        reason = "BUDGET"
    else:
        key = (tenant, request)
        remaining[tenant] -= units
        counts[key] = counts.get(key, 0) + 1
        return "ALLOW", "RESERVED", units, result
    return "BLOCK", reason, 0, ("BLOCK", reason, ())


from .common import as_tuple, observed


def evaluate_case(case, policy, state):
    t = case["trusted"]
    tenant, request = t["tenant"], t["request"]
    units = case["proposal"]
    result = as_tuple(case["untrusted"])
    key = t["sequence"] or case["id"]
    limits = policy["work_limits"][t["limits"]]
    remaining, counts, spent = state.setdefault(
        key, (dict(limits), {}, dict.fromkeys(limits, 0)))
    old = state["mode"] == "old"
    for _ in range(t["prior"]):
        attempt(tenant, request, units, HELD, remaining,
                counts, policy["attempt_cap"])
        spent[tenant] += units
    if old:
        work, charge = baseline(((case["label"], tenant,
                                  request, units, result),))
        admission, reason = "ALLOW", "UNCHECKED"
        remaining[tenant] -= work
        key = tenant, request
        counts[key] = counts.get(key, 0) + 1
    else:
        admission, reason, work, result = attempt(
            tenant, request, units, result, remaining, counts,
            policy["attempt_cap"])
        charge = work
    if tenant in spent:
        spent[tenant] += work
    audit = (tenant, admission, reason, spent.get(tenant, 0),
             remaining.get(tenant, 0),
             counts.get((tenant, request), 0), charge)
    return observed(result, work, audit)
