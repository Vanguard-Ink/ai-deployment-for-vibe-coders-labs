"""Chapter 2 offline simulation (adapted from the manuscript)."""

MIB = 1_048_576
PARAMETERS = 4_294_967_296
OTHER = (256, 1024, 2048, 768)
PROPOSALS = {16: 14, 8: 14, 4: 28}
FORMATS = (16, 8, 4)


def packed_bytes(parameters, bits):
    if type(parameters) is not int or parameters <= 0:
        raise ValueError("invalid parameter count")
    if type(bits) is not int or bits not in FORMATS:
        raise ValueError("unsupported representation")
    return (parameters * bits + 7) // 8


def weight_mib(parameters, bits):
    size = packed_bytes(parameters, bits)
    return (size + MIB - 1) // MIB


def evaluate(parameters, other, available, proposals, expected):
    if type(available) is not int or available < 0:
        raise ValueError("invalid memory budget")
    if type(other) not in (list, tuple) or len(other) != 4:
        raise ValueError("missing allowance")
    for value in other:
        if type(value) is not int or value < 0:
            raise ValueError("invalid allowance")
    if type(expected) is not int or expected <= 0:
        raise ValueError("invalid reviewed fact")
    if (type(proposals) is not dict
            or set(proposals) != set(FORMATS)):
        raise ValueError("invalid formats")
    for bits, days in proposals.items():
        if type(bits) is not int:
            raise ValueError("invalid format key")
        if type(days) is not int or days <= 0:
            raise ValueError("invalid proposal")

    rows = []
    eligible = []
    for bits in FORMATS:
        weights = weight_mib(parameters, bits)
        total = weights + sum(other)
        fits = total <= available
        quality = proposals[bits] == expected
        rows.append((bits, weights, total, fits, quality))
        if fits and quality:
            eligible.append((total, bits))
    if not eligible:
        return rows, "HOLD", None
    _, bits = min(eligible)
    return rows, "ALLOW", bits


from .common import line, main, observation, require_fields


def evaluate_case(inputs, policy, state):
    require_fields(inputs, {"available", "parameters", "other", "proposals", "detail"})
    available = inputs["available"]
    require_fields(inputs["proposals"], {"16", "8", "4"})
    proposals = {int(k): v for k, v in inputs["proposals"].items()}
    rows, decision, chosen = evaluate(
        inputs["parameters"], inputs["other"], available, proposals,
        policy["context"]["days"])
    if state.get("operating", False):
        limits = policy["chapters"]["ch02"]
        if (inputs["parameters"] != PARAMETERS
                or inputs["other"] != limits["other_mib"]
                or limits["formats"] != list(FORMATS)
                or available != 8192 or chosen != 8):
            decision, chosen = "HOLD", None
    trace = []
    if inputs["detail"] is True:
        old = weight_mib(inputs["parameters"], 16)
        trace = [line("weight-only", old, old <= available)]
        trace.extend(line(*row) for row in rows)
    elif inputs["detail"] is not False:
        raise ValueError("invalid detail")
    trace.append(line(available, decision, chosen))
    metrics = {"available_mib": available, "chosen_bits": chosen,
               "parameters": inputs["parameters"],
               "allowance_mib": sum(inputs["other"]),
               "representations": [dict(bits=b, weight_mib=w, total_mib=t,
                                        fits=f, quality=q)
                                   for b, w, t, f, q in rows]}
    return observation(decision, "FIT" if chosen else "NO_FIT",
                       trace, metrics=metrics), state


if __name__ == "__main__":
    raise SystemExit(main("ch02", evaluate_case))
