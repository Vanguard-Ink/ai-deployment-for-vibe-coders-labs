"""Chapter 1 offline simulation (adapted from the manuscript)."""

FIELDS = {
    "id", "cents", "external", "ready", "bound", "evidence"
}
API = dict(id="api", cents=2, external=True, ready=True,
           bound=False, evidence=False)
INTERNAL = dict(id="internal", cents=5, external=False,
                ready=True, bound=True, evidence=True)


def rank(route):
    return route["cents"], route["id"]


def choose(routes, restricted):
    if type(restricted) is not bool:
        raise ValueError("invalid classification")
    if type(routes) not in (list, tuple):
        raise ValueError("invalid route collection")
    ids = set()
    for r in routes:
        if type(r) is not dict or set(r) != FIELDS:
            raise ValueError("invalid route fields")
        if type(r["id"]) is not str or not r["id"]:
            raise ValueError("invalid route ID")
        if r["id"] in ids:
            raise ValueError("duplicate route ID")
        ids.add(r["id"])
        if type(r["cents"]) is not int or r["cents"] < 0:
            raise ValueError("invalid price")
        for field in ("external", "ready", "bound", "evidence"):
            if type(r[field]) is not bool:
                raise ValueError("invalid route flag")

    eligible = []
    for r in routes:
        if restricted and r["external"]:
            continue
        if r["ready"] and r["bound"] and r["evidence"]:
            eligible.append(r)
    if not eligible:
        return "HOLD", "-", 0, 0
    winner = min(eligible, key=rank)
    return "ALLOW", winner["id"], winner["cents"], 1


def show(label, result):
    decision, route, cents, dispatch = result
    print(label, decision, route, cents, dispatch)


from .common import flag, line, main, observation, require_fields, string


def evaluate_case(inputs, policy, state):
    require_fields(inputs, {"label", "routes", "restricted"})
    label, routes = string(inputs["label"]), inputs["routes"]
    restricted = flag(inputs["restricted"])
    scope = policy["context"]["tenant"] + "/" + policy["context"]["order"]
    operating = state.get("operating", False)
    decision, route, cents, dispatch = choose(routes, restricted)
    if label == "naive":
        if operating:
            return observation("HOLD", "DEMO_ONLY", ["naive HOLD"]), state
        old = min(routes, key=rank)
        tenant = "A" if old["bound"] else "B"
        trace = [line(label, old["id"], old["cents"], tenant + "/O17")]
        return observation("ALLOW", "UNCHECKED", trace,
                           route=old["id"], effects=[tenant + "/O17"],
                           metrics={"cents": old["cents"], "dispatch": 1,
                                    "scope": tenant + "/O17",
                                    "restricted": restricted}), state
    if operating and (label != "restricted" or not restricted
                      or scope != "A/O17" or route != "internal"):
        decision, route, cents, dispatch = "HOLD", "-", 0, 0
    rejected = {}
    for candidate in routes:
        reasons = []
        if restricted and candidate["external"]:
            reasons.append("RESTRICTED")
        for field in ("ready", "bound", "evidence"):
            if not candidate[field]:
                reasons.append(field.upper())
        if reasons:
            rejected[candidate["id"]] = reasons
    trace = [line(label, decision, route, cents, dispatch)]
    return observation(decision, "ELIGIBLE" if dispatch else "NO_ROUTE",
                       trace, route=route,
                       effects=["dispatch"] if dispatch else [],
                       metrics={"cents": cents, "dispatch": dispatch,
                                "scope": scope if dispatch else None,
                                "restricted": restricted,
                                "rejected": rejected}), state


if __name__ == "__main__":
    raise SystemExit(main("ch01", evaluate_case))
