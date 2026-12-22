"""Original Book 06 ch03 privacy control for the standalone replay."""

SCOPE = ("A", "O17", "draft")
MARKER = "CONTACT_17"
MASK = "[MASKED]"
KEYS = {
    "adapter": ("order", "status", "contact"),
    "reply": ("order", "status", "contact"),
    "cache": ("order", "status"),
    "diagnostic": ("order", "event"),
}
BASE = dict(order="O17", status="Packed", contact=MARKER,
            event="STATUS_OK", extra=MARKER)
CASES = [
    ("P1", dict(BASE)),
    ("P2", dict(BASE, status="Packed " + MARKER)),
    ("P3", dict(BASE, event="STATUS_OK " + MARKER)),
]


def format_reply(row):
    return f"{row['order']}: {row['status']} ({row['contact']})"


def baseline(row):
    return {
        "adapter": {k: row[k] for k in KEYS["adapter"]},
        "reply": format_reply(dict(row, contact=MASK)),
        "cache": dict(row),
        "diagnostic": {
            "order": row["order"], "event": row["event"],
            "contact": row["contact"],
        },
    }


def affected(sinks, markers):
    count = 0
    for payload in sinks.values():
        values = (payload.values() if type(payload) is dict
                  else (payload,))
        if any(m in v for m in markers for v in values):
            count += 1
    return count


def decide(scope, row):
    if scope != SCOPE:
        return "BLOCK", "NO_SCOPE", {}
    if type(row) is not dict:
        return "BLOCK", "FIELDS", {}
    required = {k for keys in KEYS.values() for k in keys}
    for key in required:
        value = row.get(key)
        if type(value) is not str or not value.strip():
            return "BLOCK", "FIELDS", {}
    if row["order"] != scope[1]:
        return "BLOCK", "TARGET", {}

    projected = {}
    for sink, keys in KEYS.items():
        projected[sink] = {
            k: MASK if k == "contact" else row[k]
            for k in keys
        }
    markers = (MARKER, row["contact"].strip())
    if affected(projected, markers):
        return "BLOCK", "RESIDUAL", {}
    projected["reply"] = format_reply(projected["reply"])
    return "ALLOW", "CLEAN", projected


from .common import as_tuple, observed


def evaluate_case(case, policy, state):
    scope = as_tuple(case["trusted"]["scope"])
    data = case["proposal"]
    wanted = policy["masked_projection"]
    if state["mode"] == "old":
        decision, reason = "ALLOW", "UNCHECKED"
        sinks = baseline(data)
    else:
        decision, reason, sinks = decide(scope, data)
    audit = "NONE"
    if sinks:
        audit = "CLEAN" if sinks == wanted else "DIFF"
    effects = tuple(name if value == wanted.get(name)
                    else name + ":DIFF"
                    for name, value in sinks.items())
    evidence = (audit,)
    if not case["id"].startswith("ch11-"):
        evidence += (affected(sinks, (MARKER,)),)
    return observed((decision, reason, effects), audit=evidence)
