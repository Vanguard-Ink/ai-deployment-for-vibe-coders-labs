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


def _analyze(rows):
    by_id = {}
    for row in rows:
        if type(row) not in (list, tuple) or len(row) != 5:
            raise ValueError("invalid event row")
        rid, start, token, end, kind = row
        if rid in by_id or rid not in ARRIVALS:
            raise ValueError("unexpected or duplicate ID")
        for value in (start, token, end):
            if type(value) is not int or value < 0:
                raise ValueError("invalid event tick")
        if not ARRIVALS[rid] <= start <= token <= end:
            raise ValueError("invalid event order")
        if kind not in ("reply", "timeout"):
            raise ValueError("invalid terminal kind")
        by_id[rid] = (start, token, end, kind)
    waits, tokens, delays = [], [], []
    failed, unfinished = [], []
    for rid, arrival in ARRIVALS.items():
        if rid not in by_id:
            unfinished.append(rid)
            continue
        start, token, end, kind = by_id[rid]
        if start < END:
            waits.append(start - arrival)
        if token < END:
            tokens.append(token - arrival)
        if end >= END:
            unfinished.append(rid)
        elif kind == "reply":
            delays.append(end - arrival)
        else:
            failed.append(rid)
    tail = p95(delays)
    assert len(delays) + len(failed) + len(unfinished) == 4
    passed = (len(delays) == 4 and tail is not None
              and tail <= 6 and not failed and not unfinished)
    decision = "ALLOW" if passed else "HOLD"
    trace = [
        line("offered", 4, "replies", f"{len(delays)}/{END}"),
        line("queue", waits, "first", tokens),
        line("checked", delays, "p95", tail),
        line("failed", failed, "unfinished", unfinished),
        decision,
    ]
    metrics = {
        "offered": 4,
        "replies": len(delays),
        "window_ticks": END,
        "queue_waits": waits,
        "first_tokens": tokens,
        "checked_delays": delays,
        "p95_ticks": tail,
        "failed": failed,
        "unfinished": unfinished,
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
    passed, decision, body, metrics = _analyze(rows)
    trace = [label] + body
    reason = "LOAD_OK" if passed else "LOAD_HOLD"
    return observation(decision, reason, trace,
                       work=len(rows), metrics=metrics), state


if __name__ == "__main__":
    raise SystemExit(main("ch07", evaluate_case))
