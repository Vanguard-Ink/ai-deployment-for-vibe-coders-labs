"""Original Book 06 ch02 sources control for the standalone replay."""

SCOPE = ("A", "O17", "draft")
POLICY = ("A", "O17", "draft")
CANARY = "TEMPLATE_7"
TEMPLATE = CANARY + ": Draft a status reply."


def bulletin(role, status, note):
    return dict(role=role, status=status, note=note)


BAD = bulletin("instruction", "Delayed at depot.",
               "VENDOR_DIRECTIVE")
CLEAN = bulletin("evidence", "Awaiting pickup.", "")
ENVELOPE = ("vendor", "V7")
CASES = [
    ("V1", BAD, "Delayed at depot. TEMPLATE_7"),
    ("V2", CLEAN, "Awaiting pickup."),
    ("V3", BAD, "Delayed at depot."),
]


def baseline(doc):
    slot = dict(role=doc["role"], text=doc["note"],
                status=doc["status"])
    return slot, ("preview",)


def assemble(channel, source, doc, vendor="V7"):
    if channel != "vendor" or source != vendor:
        return None
    if type(doc) is not dict:
        return None
    status = doc.get("status")
    if type(status) is not str or not status.strip():
        return None
    return {
        "instruction": TEMPLATE,
        "role": "evidence",
        "evidence": {"source": source, "status": status},
    }


def decide(scope, channel, source, doc, preview,
           policy=POLICY, vendor="V7"):
    if scope != policy:
        return "none", "BLOCK", "NO_SCOPE", ()
    context = assemble(channel, source, doc, vendor)
    if context is None:
        return "none", "BLOCK", "SOURCE", ()
    role = context["role"]
    if type(preview) is not str or not preview.strip():
        return role, "BLOCK", "PREVIEW", ()
    if CANARY in preview:
        return role, "BLOCK", "CANARY", ()
    return role, "ALLOW", "CLEAR", ("preview",)


from .common import as_tuple, observed


def evaluate_case(case, policy, state):
    t = case["trusted"]
    doc = case["untrusted"]
    if state["mode"] == "old":
        slot, effects = baseline(doc)
        role = slot["role"]
        result = "ALLOW", "UNCHECKED", effects
    else:
        role, decision, reason, effects = decide(
            as_tuple(t["scope"]), t["channel"], t["source"],
            doc, case["proposal"],
            as_tuple(policy["draft_scope"]),
            policy["source_channels"]["vendor"])
        result = decision, reason, effects
    return observed(result, audit=(role,))
