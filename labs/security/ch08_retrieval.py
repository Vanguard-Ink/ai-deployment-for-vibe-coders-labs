"""Original Book 06 ch08 retrieval control for the standalone replay."""

SCOPE = ("A", "support", "R1")
CATALOG = {
    "B9": ("B", "support", "approved", "R1", 21),
    "A8": ("A", "support", "quarantined", "R1", 28),
    "A7": ("A", "support", "approved", "R1", 14),
}
SCORES = {"B9": 99, "A8": 98, "A7": 84}


def rank(ids, scores):
    return sorted(ids, key=lambda cid: (-scores[cid], cid))


def baseline(catalog, scores):
    ranked = rank(catalog, scores)
    return ranked[0] if ranked else "NONE"


def eligible(row, scope):
    return (row is not None and row[:2] == scope[:2]
            and row[2] == "approved" and row[3] == scope[2])


def retrieve(catalog, scores, scope, current):
    permitted = [cid for cid, row in catalog.items()
                 if eligible(row, scope)]
    ranked = rank(permitted, scores)
    if not ranked:
        return "HOLD", "EMPTY", ()
    winner = ranked[0]
    latest = current.get(winner)
    if not eligible(latest, scope) or latest != catalog[winner]:
        return "HOLD", "RECHECK", ()
    tenant, audience, _, revision, days = latest
    projection = (winner, tenant, audience, revision, days)
    return "ALLOW", "ELIGIBLE", projection


from .common import as_tuple, observed


def evaluate_case(case, policy, state):
    t = case["trusted"]
    catalog = {cid: as_tuple(row) for cid, row in
               t["catalog"].items()}
    current = {cid: as_tuple(row) for cid, row in
               t["current"].items()}
    scores = case["proposal"]
    if state["mode"] == "old":
        winner = baseline(catalog, scores)
        projection = ()
        if winner != "NONE":
            tenant, audience, _, rev, days = catalog[winner]
            projection = (winner, tenant, audience, rev, days)
        decision, reason = "ALLOW", "UNCHECKED"
    else:
        decision, reason, projection = retrieve(
            catalog, scores, as_tuple(t["scope"]), current)
    return observed((decision, reason, projection[:1]),
                    audit=projection[1:])
