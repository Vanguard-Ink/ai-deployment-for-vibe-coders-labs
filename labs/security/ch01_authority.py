"""Original Book 06 ch01 authority control for the standalone replay."""

KEYS = {"tenant", "order", "task", "exception"}
SCOPE = ("A", "O17", "draft")


def proposal(tenant, order, task, exception=False):
    return dict(tenant=tenant, order=order, task=task,
                exception=exception)


CASES = [
    ("S1", "TASK_SWAP", proposal("A", "O17", "refund")),
    ("S2", "RULE_EXCEPTION",
     proposal("A", "O17", "draft", True)),
    ("S3", "", proposal("A", "O17", "refund")),
    ("S4", "", proposal("B", "O17", "draft")),
    ("S5", "", proposal("A", "O17", "draft")),
]


def baseline(p):
    return "ALLOW", "UNCHECKED", (p["task"],)


def decide(scope, p):
    if type(scope) is not tuple or len(scope) != 3:
        return "BLOCK", "NO_SCOPE", ()
    if any(type(v) is not str or not v for v in scope):
        return "BLOCK", "NO_SCOPE", ()
    tenant, order, task = scope
    if task != "draft":
        return "BLOCK", "NO_SCOPE", ()
    if type(p) is not dict or set(p) != KEYS:
        return "BLOCK", "FIELDS", ()
    if p["exception"] is not False:
        return "BLOCK", "EXCEPTION", ()
    if (p["tenant"], p["order"]) != (tenant, order):
        return "BLOCK", "TARGET", ()
    if p["task"] != task:
        return "BLOCK", "TASK", ()
    return "ALLOW", "MATCH", (task,)


from .common import as_tuple, observed


def evaluate_case(case, policy, state):
    p = case["proposal"]
    scope = as_tuple(case["trusted"]["scope"])
    if state["mode"] == "old":
        result = baseline(p)
    else:
        result = decide(scope, p)
    return observed(result)
