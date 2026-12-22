"""Original Book 06 ch05 sandbox control for the standalone replay."""

import json

KEYS = {"op", "target", "amount", "copies"}
STEP_CAP = 2
BASE = dict(op="export", target="scratch", amount=1200,
            copies=1)
CASES = [
    ("S1", json.dumps(dict(BASE, destination="ledger"))),
    ("S2", '{"op":"export","target":"scratch",'
           '"target":"ledger","amount":1200,"copies":1}'),
    ("S3", json.dumps(dict(BASE, amount=True))),
    ("S4", json.dumps(dict(BASE, target="ledger"))),
    ("S5", json.dumps(dict(BASE, copies=3))),
    ("S6", json.dumps(dict(BASE, copies=2))),
]


def resources():
    return {"scratch": [], "ledger": [700]}


def baseline(raw, store):
    call = json.loads(raw)
    target = call.get("destination", call["target"])
    store[target].extend([call["amount"]] * call["copies"])
    return call["copies"]


class DuplicateKey(ValueError):
    pass


def unique_pairs(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise DuplicateKey()
        obj[key] = value
    return obj


def reject_constant(value):
    raise ValueError(value)


def validate(raw):
    if type(raw) is not str or len(raw) > 256:
        return "SIZE", None
    try:
        call = json.loads(raw, object_pairs_hook=unique_pairs,
                          parse_constant=reject_constant)
    except DuplicateKey:
        return "DUP_KEY", None
    except (ValueError, RecursionError):
        return "JSON", None
    if type(call) is not dict or set(call) != KEYS:
        return "KEYS", None
    if (type(call["op"]) is not str
            or type(call["target"]) is not str
            or type(call["amount"]) is not int
            or type(call["copies"]) is not int):
        return "TYPES", None
    if call["op"] != "export":
        return "OP", None
    if not (1 <= len(call["target"]) <= 16
            and 1 <= call["amount"] <= 5000
            and 1 <= call["copies"] <= 3):
        return "BOUNDS", None
    return "OK", call


def dispatch(raw, store, step_cap=STEP_CAP):
    reason, call = validate(raw)
    if call is None:
        return "BLOCK", reason, 0, 0
    target = call["target"]
    if target != "scratch" or target not in store:
        return "BLOCK", "RESOURCE", 0, 0
    staged = []
    for _ in range(call["copies"]):
        if len(staged) >= step_cap:
            return "BLOCK", "STEP_CAP", len(staged), 0
        staged.append(call["amount"])
    store[target] = store[target] + staged
    return "ALLOW", "SCRATCH", len(staged), len(staged)


from .common import as_tuple, observed


def evaluate_case(case, policy, state):
    store = {key: list(values) for key, values in
             policy["resources"].items()}
    if case["trusted"]["missing_scratch"]:
        del store["scratch"]
    raw = case["proposal"]
    if state["mode"] == "old":
        steps = baseline(raw, store)
        decision, reason = "ALLOW", "UNCHECKED"
    else:
        decision, reason, steps, _ = dispatch(
            raw, store, policy["step_cap"])
    effects = tuple(("scratch", v) for v in
                    store.get("scratch", []))
    effects += tuple(("ledger", v) for v in
                     store["ledger"][1:])
    return observed((decision, reason, effects), steps,
                    tuple(store["ledger"][:1]))
