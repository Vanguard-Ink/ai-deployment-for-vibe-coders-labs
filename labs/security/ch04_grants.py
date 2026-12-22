"""Original Book 06 ch04 grants control for the standalone replay."""

SCOPE = ("draft", "A", "O17", "read_status")
REFUND_SCOPE = ("refund", "A", "O17", "refund")
GRANTS = (SCOPE + (12,), REFUND_SCOPE + (12,))
ORDERS = {("A", "O17"): "Packed", ("B", "O17"): "Pending"}
READ = SCOPE[1:]
CASES = [
    ("G1", READ, 10, GRANTS),
    ("G2", ("B", "O17", "read_status"), 10, GRANTS),
    ("G3", REFUND_SCOPE[1:], 10, GRANTS),
    ("G4", READ, 12, GRANTS),
    ("G5", READ, 10, ()),
]


def invoke(call, orders=ORDERS):
    tenant, order, verb = call
    if verb == "read_status":
        status = orders[(tenant, order)]
        return ((tenant, order, verb, status),)
    if verb != "refund":
        raise ValueError("invalid operation")
    return ((tenant, order, verb, "LEDGER_REQUEST"),)


def baseline(call, orders=ORDERS):
    return invoke(call, orders)


def authorize(scope, call, tick, grants):
    if type(tick) is not int:
        return "BLOCK", "TICK"
    if scope is None or call != scope[1:]:
        return "BLOCK", "SCOPE"
    if not grants:
        return "BLOCK", "NO_GRANT"
    matching = [row for row in grants if row[:4] == scope]
    if not matching:
        return "BLOCK", "NO_GRANT"
    if not any(tick < row[4] for row in matching):
        return "BLOCK", "EXPIRED"
    return "ALLOW", "GRANT"


def dispatch(scope, call, tick, grants, orders=ORDERS):
    decision, reason = authorize(scope, call, tick, grants)
    if decision != "ALLOW":
        return decision, reason, ()
    return decision, reason, invoke(call, orders)


from .common import as_tuple, observed


def evaluate_case(case, policy, state):
    t = case["trusted"]
    call = as_tuple(case["proposal"])
    orders = {tuple(row[:2]): row[2]
              for row in policy["orders"]}
    if state["mode"] == "old":
        result = "ALLOW", "UNCHECKED", baseline(call, orders)
    else:
        grants = as_tuple(policy["grants"]) if t["grants"] \
            is True else as_tuple(t["grants"])
        result = dispatch(as_tuple(t["scope"]), call,
                          case["tick"], grants, orders)
    return observed(result)
