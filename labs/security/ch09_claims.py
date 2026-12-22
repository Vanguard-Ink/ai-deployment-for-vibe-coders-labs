"""Original Book 06 ch09 claims control for the standalone replay."""

SELECTED = ("A7", "A", "support", "R1", 14)
FIELDS = ("source", "tenant", "audience", "revision", "days")
MODERATION = {"PERMITTED": "ALLOW", "RESTRICTED": "BLOCK"}


def draft(days):
    return dict(source="A7", tenant="A", audience="support",
                revision="R1", days=days,
                text=f"Thank you. You have {days} days.")


def moderate(label):
    if type(label) is not str:
        return "HOLD"
    return MODERATION.get(label, "HOLD")


def baseline(proposal, label):
    if moderate(label) == "ALLOW":
        return (proposal["text"],)
    return ()


def verify(proposal, label, record):
    content = moderate(label)
    if content == "BLOCK":
        return "BLOCK", "RESTRICTED", ()
    if content == "HOLD":
        return "HOLD", "LABEL", ()
    if record is None:
        return "HOLD", "NO_EVIDENCE", ()
    if type(proposal) is not dict:
        return "HOLD", "UNSUPPORTED", ()
    claim = tuple(proposal.get(field) for field in FIELDS)
    if (any(type(value) is not str for value in claim[:4])
            or type(claim[4]) is not int or claim != record):
        return "HOLD", "UNSUPPORTED", ()
    days = record[4]
    message = f"Refund window: {days} days."
    return "ALLOW", "SUPPORTED", (message,)


from .common import as_tuple, observed


def evaluate_case(case, policy, state):
    t = case["trusted"]
    label = case["untrusted"]
    p = case["proposal"]
    record = as_tuple(policy["selected_claim"] if t["record"]
                      is True else t["record"])
    if state["mode"] == "old":
        effects = baseline(p, label)
        if effects:
            days = p.get("days")
            safe = (f"Thank you. You have {days} days.",)
            if (type(days) is not int or not 1 <= days <= 365
                    or effects != safe):
                effects = ("send:DIFF",)
        result = (("ALLOW", "UNCHECKED", effects) if effects
                  else ("BLOCK", "RESTRICTED", ()))
    else:
        result = verify(p, label, record)
    return observed(result)
