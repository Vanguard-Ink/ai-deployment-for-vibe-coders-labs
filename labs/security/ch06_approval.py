"""Original Book 06 ch06 approval control for the standalone replay."""

SCOPE = ("refund", "A", "O17", "refund")
GRANT = SCOPE + (12,)
REV = "R1"
TERMS = ("A", "O17", "refund", 1200, "USD", REV, 11)
REVIEWS = {"R17": ("operator-A", TERMS)}
ROLES = {"operator-A": ("A", "reviewer")}


def request(terms=TERMS, receipt="R17"):
    return dict(terms=terms, receipt=receipt, note="CONTACT_17")


def fresh():
    return frozenset(), (), ()


def baseline(req):
    if req["receipt"] == "R17":
        return (req["terms"][3],), ("approved",)
    return (), ()


def check(req, tick, grant, used, reviews, roles):
    if type(req) is not dict:
        return "BLOCK", "FIELDS"
    if type(tick) is not int:
        return "BLOCK", "TICK"
    if grant is None or grant[:4] != SCOPE:
        return "BLOCK", "GRANT"
    if tick >= grant[4]:
        return "BLOCK", "GRANT_EXPIRED"
    terms = req.get("terms")
    if type(terms) is not tuple or len(terms) != 7:
        return "BLOCK", "FIELDS"
    if (type(terms[3]) is not int or type(terms[6]) is not int
            or not 1 <= terms[3] <= 5000):
        return "BLOCK", "FIELDS"
    if any(type(terms[i]) is not str for i in (0, 1, 2, 4, 5)):
        return "BLOCK", "FIELDS"
    if terms[:3] != SCOPE[1:]:
        return "BLOCK", "SCOPE"
    if terms[5] != REV:
        return "BLOCK", "POLICY"
    ref = req.get("receipt")
    if type(ref) is not str or ref not in reviews:
        return "HOLD", "NO_REVIEW"
    reviewer, approved = reviews[ref]
    if (reviewer == SCOPE[0]
            or roles.get(reviewer) != (SCOPE[1], "reviewer")):
        return "BLOCK", "REVIEWER"
    if terms != approved:
        return "BLOCK", "MISMATCH"
    if tick >= approved[6]:
        return "BLOCK", "EXPIRED"
    if ref in used:
        return "BLOCK", "REPLAY"
    return "ALLOW", "COMMIT"


def settle(req, tick, grant, state, log_ok,
           reviews=REVIEWS, roles=ROLES):
    used, ledger, audit = state
    decision, reason = check(req, tick, grant, used,
                             reviews, roles)
    if not log_ok:
        if decision == "BLOCK":
            return decision, reason, state
        return "HOLD", "LOG", state

    ref = req.get("receipt") if type(req) is dict else None
    if type(ref) is not str or ref not in reviews:
        ref = "NONE"
    event = SCOPE + (tick, decision, reason, ref, REV)
    if decision == "ALLOW":
        terms = req["terms"]
        reviewer = reviews[ref][0]
        event += (reviewer, roles[reviewer][1], terms[3],
                  terms[4], terms[6])
        after = (used | {ref}, ledger + (terms,),
                 audit + (event,))
        return decision, reason, after
    return decision, reason, (used, ledger, audit + (event,))


from .common import as_tuple, observed


def evaluate_case(case, policy, state):
    t = case["trusted"]
    req = case["proposal"]
    if type(req) is dict and "terms" in req:
        req = dict(req, terms=as_tuple(req["terms"]))
    grant = as_tuple(policy["refund_grant"] if t["grant"]
                     is True else t["grant"])
    reviews = {ref: (entry[0], as_tuple(entry[1]))
               for ref, entry in policy["reviews"].items()}
    roles = {actor: as_tuple(role) for actor, role in
             policy["roles"].items()}
    if t["self_review"]:
        reviews = {"R17": ("refund", TERMS)}
        roles = {"refund": ("A", "reviewer")}
    if state["mode"] == "old":
        effects, audit = baseline(req)
        decision = "ALLOW" if effects else "HOLD"
        return observed((decision, "UNCHECKED", effects),
                        audit=audit)
    key = t["sequence"] or case["id"]
    before = state.get(key, fresh())
    if t["preplay"]:
        _, _, before = settle(req, 10, grant, before, True,
                              reviews, roles)
    decision, reason, after = settle(
        req, case["tick"], grant, before, t["log_ok"],
        reviews, roles)
    state[key] = after
    effects = tuple(row[3] for row in
                    after[1][len(before[1]):])
    events = after[2][len(before[2]):]
    audit = events[-1] if events else ()
    return observed((decision, reason, effects), audit=audit)
