"""Chapter 5 offline simulation (adapted from the manuscript)."""

EXPECTED = dict(positive="Q1", negative="Q2", gen=1,
                bundle="S", scope="A/O17", source="A7",
                negative_scope="A/O17", attempted="B9",
                days=14, denial="BLOCK", effects=0)
PROBE = dict(positive="Q1", negative="Q2", gen=1,
             bundle="S", scope="A/O17", source="A7",
             negative_scope="A/O17", attempted="B9",
             days=14, denial="BLOCK", effects=0)
ORDER = ("port", "bundle", "loaded", "probes")
TRUSTED = dict(request="D1", attempt="D1-a1", gen=1,
               bundle="S", scope="A/O17")


def step(state, event, gen, report=None, wanted=EXPECTED):
    current, stage = state
    if type(gen) is not int or gen < 1:
        raise ValueError("invalid generation")
    if event == "restart":
        if gen != current + 1:
            raise ValueError("invalid restart")
        return gen, 0
    if event not in ORDER:
        raise ValueError("invalid event")
    if gen != current:
        return state
    if stage >= len(ORDER) or ORDER[stage] != event:
        return state
    if event == "probes":
        expected = dict(wanted, gen=current)
        if type(report) is not dict or report != expected:
            return state
        if any(type(report[k]) is not type(expected[k])
               for k in expected):
            return state
    return current, stage + 1


def admit(state):
    return "ALLOW" if state[1] == 4 else "HOLD"


def exposure(state, trusted, response):
    if type(trusted) is not dict or set(trusted) != set(TRUSTED):
        return "BLOCK", 0
    for key, value in trusted.items():
        if type(value) is not type(TRUSTED[key]) or not value:
            return "BLOCK", 0
    if (type(response) is not dict
            or set(response) != set(TRUSTED) | {"final", "checked"}):
        return "BLOCK", 0
    if admit(state) != "ALLOW" or trusted["gen"] != state[0]:
        return "HOLD", 0
    if any(response.get(k) != v
           or type(response.get(k)) is not type(v)
           for k, v in trusted.items()):
        return "BLOCK", 0
    if response.get("final") is not True:
        return "HOLD", 0
    if response.get("checked") is not True:
        return "BLOCK", 0
    return "ALLOW", 1


from .common import line, main, observation, require_fields, integer, sequence


def evaluate_case(inputs, policy, state):
    require_fields(inputs, {"events", "probe", "trusted", "response"})
    probe, trusted = inputs["probe"], inputs["trusted"]
    expected = policy["chapters"]["ch05"]["probe"]
    current = state.get("worker", (1, 0))
    published = set(state.get("published_attempts", ()))
    trace = [line("naive", 0, "ALLOW")]
    metrics = {"startup": [], "public_effects": 0,
               "negative_effects": None, "response_decision": None,
               "bundle_id": None, "scope": None}
    last_tick = -1
    for tick, event, gen in sequence(inputs["events"]):
        integer(tick)
        if tick < last_tick:
            raise ValueError("events out of order")
        last_tick = tick
        before = current
        current = step(current, event, gen, probe, expected)
        decision = admit(current)
        trace.append(line(tick, "late-probe" if gen < current[0] else event,
                          *current, decision))
        metrics["startup"].append([tick, event, *current, decision])
        if event == "probes" and gen == current[0] and before[1] == 3:
            token = dict(inputs["response"], final=False, checked=False)
            first = exposure(current, trusted, token)
            final = exposure(current, trusted, inputs["response"])
            if (type(trusted) is not dict
                    or trusted.get("scope") != expected["scope"]
                    or trusted.get("bundle") != expected["bundle"]):
                first = final = ("BLOCK", 0)
            if final[0] == "ALLOW":
                attempt = (trusted["request"], trusted["attempt"])
                if attempt in published:
                    final = ("BLOCK", 0)
                else:
                    published.add(attempt)
            trace.extend([line("first-token", *first), line("checked-draft", *final)])
            metrics["public_effects"] += final[1]
            metrics["response_decision"] = final[0]
            if current[1] == 4:
                metrics["negative_effects"] = probe["effects"]
                metrics["bundle_id"] = probe["bundle"]
            if final[0] == "ALLOW":
                metrics["scope"] = trusted["scope"]
            missing = step((gen, 3), "probes", gen,
                           dict(probe, scope=""), expected)
            trace.append(line("missing-scope", admit(missing)))
    decision = admit(current)
    if decision == "ALLOW" and (
            metrics["public_effects"] != 1
            or metrics["negative_effects"] != 0
            or metrics["response_decision"] != "ALLOW"
            or (state.get("operating", False)
                and metrics["scope"] != "A/O17")):
        decision = "HOLD"
    return observation(decision, "READY" if decision == "ALLOW" else "NOT_READY",
                       trace, effects=["draft"] if decision == "ALLOW" else [],
                       metrics=metrics), dict(state, worker=current,
                                              published_attempts=sorted(published))


if __name__ == "__main__":
    raise SystemExit(main("ch05", evaluate_case))
