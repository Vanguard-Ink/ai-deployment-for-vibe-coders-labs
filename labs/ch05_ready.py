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
    current = (1, 0)
    trace = [line("naive", 0, "ALLOW")]
    metrics = {"startup": [], "public_effects": 0}
    for tick, event, gen in sequence(inputs["events"]):
        integer(tick)
        current = step(current, event, gen, probe, expected)
        decision = admit(current)
        trace.append(line(tick, "late-probe" if gen < current[0] else event,
                          *current, decision))
        metrics["startup"].append([tick, event, *current, decision])
        if event == "probes" and gen == current[0]:
            token = dict(inputs["response"], final=False, checked=False)
            first = exposure(current, trusted, token)
            final = exposure(current, trusted, inputs["response"])
            trace.extend([line("first-token", *first), line("checked-draft", *final)])
            metrics["public_effects"] += final[1]
            missing = step((gen, 3), "probes", gen,
                           dict(probe, scope=""), expected)
            trace.append(line("missing-scope", admit(missing)))
    return observation(admit(current), "READY" if admit(current) == "ALLOW" else "NOT_READY",
                       trace, metrics=metrics), {"worker": current}


if __name__ == "__main__":
    raise SystemExit(main("ch05", evaluate_case))
