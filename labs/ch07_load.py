"""Chapter 7 offline simulation (adapted from the manuscript)."""

ARRIVALS = dict(A=0, B=0, C=1, D=1)
END = 10
TWO = [
    ("A", 0, 1, 3, "reply"),
    ("B", 0, 1, 4, "reply"),
    ("C", 3, 4, 6, "reply"),
    ("D", 4, 5, 7, "reply"),
]
FOUR = [
    ("A", 0, 1, 2, "reply"),
    ("B", 0, 1, 2, "reply"),
    ("C", 1, 2, 9, "timeout"),
    ("D", 1, 2, 9, "timeout"),
]


def p95(values):
    ordered = sorted(values)
    if not ordered:
        return None
    rank = (95 * len(ordered) + 99) // 100
    return ordered[rank - 1]


def capacity_starts(arrivals, terminals, slots):
    """Assign in offer order, releasing slots at their terminal tick."""
    if type(slots) is not int or slots <= 0:
        raise ValueError("invalid slot count")
    if (list(arrivals.values()) != sorted(arrivals.values())
            or set(arrivals) != set(terminals)):
        return None
    available = [0] * slots
    starts = {}
    for rid, arrival in arrivals.items():
        slot = min(range(slots), key=available.__getitem__)
        start = max(arrival, available[slot])
        end = terminals[rid]
        if end < start:
            return None
        starts[rid] = start
        available[slot] = end
    return starts


def _analyze(rows, slots=2, arrivals=None, window_ticks=END,
             required_replies=4, max_p95_ticks=6):
    arrivals = ARRIVALS if arrivals is None else arrivals
    for arrival in arrivals.values():
        if type(arrival) is not int or not 0 <= arrival < window_ticks:
            raise ValueError("invalid arrival")
    by_id = {}
    for row in rows:
        if type(row) not in (list, tuple) or len(row) != 5:
            raise ValueError("invalid event row")
        rid, start, token, end, kind = row
        if rid in by_id or rid not in arrivals:
            raise ValueError("unexpected or duplicate ID")
        for value in (start, token, end):
            if type(value) is not int or value < 0:
                raise ValueError("invalid event tick")
        if not arrivals[rid] <= start <= token <= end:
            raise ValueError("invalid event order")
        if kind not in ("reply", "timeout"):
            raise ValueError("invalid terminal kind")
        by_id[rid] = (start, token, end, kind)
    waits, tokens, delays = [], [], []
    failed, unfinished = [], []
    for rid, arrival in arrivals.items():
        if rid not in by_id:
            unfinished.append(rid)
            continue
        start, token, end, kind = by_id[rid]
        if start < window_ticks:
            waits.append(start - arrival)
        if token < window_ticks:
            tokens.append(token - arrival)
        if end >= window_ticks:
            unfinished.append(rid)
        elif kind == "reply":
            delays.append(end - arrival)
        else:
            failed.append(rid)
    tail = p95(delays)
    if len(delays) + len(failed) + len(unfinished) != len(arrivals):
        raise ValueError("unreconciled offered work")
    schedule = capacity_starts(arrivals, {rid: row[2] for rid, row in by_id.items()}, slots)
    schedule_ok = (schedule is not None
                   and schedule == {rid: row[0] for rid, row in by_id.items()})
    passed = (len(delays) == len(arrivals) == required_replies
              and tail is not None and tail <= max_p95_ticks
              and not failed and not unfinished and schedule_ok)
    decision = "ALLOW" if passed else "HOLD"
    trace = [
        line("offered", len(arrivals), "replies", f"{len(delays)}/{window_ticks}"),
        line("queue", waits, "first", tokens),
        line("checked", delays, "p95", tail),
        line("failed", failed, "unfinished", unfinished),
        decision,
    ]
    metrics = {
        "offered": len(arrivals),
        "replies": len(delays),
        "window_ticks": window_ticks,
        "queue_waits": waits,
        "first_tokens": tokens,
        "checked_delays": delays,
        "p95_ticks": tail,
        "failed": failed,
        "unfinished": unfinished,
        "slots": slots,
        "schedule_ok": schedule_ok,
        "arrivals": dict(arrivals),
        "terminals": {rid: row[2] for rid, row in by_id.items()},
    }
    return passed, decision, trace, metrics


def evaluate(rows):
    passed, _, trace, _ = _analyze(rows)
    for row in trace:
        print(row)
    return passed


from .common import line, main, observation, require_fields, sequence, string


def evaluate_case(inputs, policy, state):
    require_fields(inputs, {"label", "rows"})
    label = string(inputs["label"])
    rows = sequence(inputs["rows"])
    limits = policy["chapters"]["ch07"]
    operating = state.get("operating", False)
    slots = 4 if label == "four slots" and not operating else 2
    passed, decision, body, metrics = _analyze(
        rows, slots, window_ticks=limits["window_ticks"],
        required_replies=limits["required_replies"],
        max_p95_ticks=limits["max_p95_ticks"])
    if operating and label != "two slots":
        passed = False
        decision = body[-1] = "HOLD"
    trace = [label] + body
    reason = "LOAD_OK" if passed else "LOAD_HOLD"
    return observation(decision, reason, trace,
                       work=len(rows), metrics=metrics), state


if __name__ == "__main__":
    raise SystemExit(main("ch07", evaluate_case))
