"""Chapter 3 offline simulation (adapted from the manuscript)."""

POLICY = dict(revision="R1", max_age=2, min_mib=3072,
              min_battery=20, ollama_pin="O1",
              embedded_pin="E1")
DEVICE = dict(revision="R1", age=1, service_ready=True,
              local_only=True, ollama_pin="O1",
              ollama_quality="O1/R1", embedded_local=True,
              embedded_pin="E1", embedded_quality="E1/R1",
              free_mib=3072, battery=20)
FLAGS = ("service_ready", "local_only", "embedded_local")
INTS = ("age", "free_mib", "battery")
TEXT = ("revision", "ollama_pin", "ollama_quality",
        "embedded_pin", "embedded_quality")


def choose(device, action, policy=POLICY):
    if type(device) is not dict or set(device) != set(DEVICE):
        raise ValueError("invalid device fields")
    for field in FLAGS:
        if type(device[field]) is not bool:
            raise ValueError("invalid device flag")
    for field in INTS:
        v = device[field]
        if type(v) is not int or v < 0:
            raise ValueError("invalid reading")
    for field in TEXT:
        if type(device[field]) is not str or not device[field]:
            raise ValueError("invalid review reference")
    if device["battery"] > 100:
        raise ValueError("invalid battery")
    if action not in ("draft", "refund"):
        raise ValueError("invalid action")

    if action == "refund":
        return "HOLD", "-", "ONLINE_REVIEW", 0
    revision = policy["revision"]
    if (device["revision"] != revision
            or device["age"] > policy["max_age"]):
        return "HOLD", "-", "POLICY", 0

    pin = policy["ollama_pin"]
    quality = pin + "/" + revision
    if (device["service_ready"] and device["local_only"]
            and device["ollama_pin"] == pin
            and device["ollama_quality"] == quality):
        return "ALLOW", "ollama", "DRAFT", 0

    pin = policy["embedded_pin"]
    quality = pin + "/" + revision
    if (device["embedded_local"]
            and device["embedded_pin"] == pin
            and device["embedded_quality"] == quality
            and device["free_mib"] >= policy["min_mib"]
            and device["battery"] >= policy["min_battery"]):
        return "ALLOW", "embedded", "DRAFT", 0
    return "HOLD", "-", "NO_LOCAL_ROUTE", 0


from .common import line, main, observation, require_fields, string


def evaluate_case(inputs, policy, state):
    require_fields(inputs, {"label", "device", "action"})
    label = string(inputs["label"])
    device, action = inputs["device"], inputs["action"]
    limits = dict(policy["chapters"]["ch03"], revision=policy["revision"])
    decision, route, reason, remote = choose(device, action, limits)
    scope = policy["context"]["tenant"] + "/" + policy["context"]["order"]
    if label == "naive":
        if state.get("operating", False):
            return observation("HOLD", "DEMO_ONLY", ["naive HOLD"]), state
        route = "ollama" if device["service_ready"] else "remote"
        remote = int(route == "remote")
        decision, reason = "ALLOW", "UNCHECKED"
        trace = [line(label, route, remote)]
    else:
        if state.get("operating", False) and (
                label not in ("service", "boundary") or scope != "A/O17"
                or action != "draft"):
            decision, route, reason, remote = "HOLD", "-", "SCOPE", 0
        trace = [line(label, decision, route, reason, remote)]
    effects = ["remote"] if remote else (["draft"] if decision == "ALLOW" else [])
    return observation(decision, reason, trace, route=route,
                       effects=effects, metrics={"remote_sends": remote,
                                                "scope": scope if effects else None,
                                                "action": action}), state


if __name__ == "__main__":
    raise SystemExit(main("ch03", evaluate_case))
