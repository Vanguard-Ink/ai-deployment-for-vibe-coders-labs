"""Chapter 8 offline simulation (adapted from the manuscript)."""

ARRIVALS = ["A", "B", "C", "D"]
CAP, SLOTS, BOOT, RUN = 2, 2, 2, 3


def _burst(floor):
    if type(floor) is not int or floor < 0 or floor > CAP:
        raise ValueError("invalid floor")
    ready = {i: [] for i in range(floor)}
    idle = dict.fromkeys(ready, 0)
    starting, draining, starts = {}, set(), {}
    queue = []
    next_id = floor
    trace = ["tick queue age starting ready busy drain orders"]
    for tick in range(9):
        draining.clear()
        for rid, ends in ready.items():
            ready[rid] = [end for end in ends if end > tick]
        for rid, due in list(starting.items()):
            if due == tick:
                starting.pop(rid)
                ready[rid], idle[rid] = [], 0
        if tick == 0:
            queue.extend(ARRIVALS)
        for rid, ends in ready.items():
            while queue and len(ends) < SLOTS:
                starts[queue.pop(0)] = tick
                ends.append(tick + RUN)
        uncovered = max(0, len(queue) - SLOTS * len(starting))
        room = CAP - len(ready) - len(starting)
        orders = min(room, (uncovered + SLOTS - 1) // SLOTS)
        for _ in range(orders):
            starting[next_id] = tick + BOOT
            next_id += 1
        for rid, ends in list(ready.items()):
            if (not queue and not ends and idle[rid] >= 2
                    and len(ready) > floor):
                draining.add(rid)
                del ready[rid], idle[rid]
            else:
                idle[rid] = (
                    idle[rid] + 1 if not queue and not ends else 0
                )
        assert len(ready) + len(starting) + len(draining) <= CAP
        busy = sum(len(ends) for ends in ready.values())
        assert busy <= SLOTS * len(ready)
        age = str(tick) if queue else "-"
        trace.append(line(tick, len(queue), age, len(starting), len(ready),
                          busy, len(draining), orders))
    assert not queue and not starting and len(ready) == floor
    assert all(not ends for ends in ready.values())
    early = sum(tick <= 1 for tick in starts.values())
    trace.append(line("starts", list(starts.values()), "early", early))
    passed = len(starts) == 4 and early >= 2
    return passed, list(starts.values()), early, trace


def burst(floor):
    passed, _, _, trace = _burst(floor)
    for row in trace:
        print(row)
    return passed


def _load_analysis(arrivals=None, terminals=None, limits=None):
    arrivals = [0, 0, 1, 1] if arrivals is None else arrivals
    terminals = [3, 4, 6, 7] if terminals is None else terminals
    if len(arrivals) != len(terminals):
        raise ValueError("mismatched load arrays")
    for s, e in zip(arrivals, terminals):
        if type(s) is not int or type(e) is not int or s < 0 or e < s:
            raise ValueError("invalid load ticks")
    from .ch07_load import _analyze, capacity_starts
    ids = ARRIVALS[:len(arrivals)] + [f"Q{i}" for i in range(4, len(arrivals))]
    offered = dict(zip(ids, arrivals))
    done = dict(zip(ids, terminals))
    starts = capacity_starts(offered, done, SLOTS)
    rows = [] if starts is None else [
        (rid, start, min(start + 1, done[rid]), done[rid], "reply")
        for rid, start in starts.items()]
    passed, _, _, metrics = _analyze(
        rows, SLOTS, arrivals=offered, **(limits or {}))
    replies, tail = metrics["replies"], metrics["p95_ticks"]
    return passed, replies, tail, line("load replies", replies, "p95", tail), metrics


def _load_check(arrivals=None, terminals=None):
    return _load_analysis(arrivals, terminals)[:4]


def load_check():
    passed, _, _, text = _load_check()
    print(text)
    return passed


def reserve(remaining, record, key, payload, units):
    if type(units) is not int or units <= 0:
        raise ValueError("invalid units")
    tenant = key[0]
    if tenant not in remaining:
        raise ValueError("unknown tenant")
    if key in record:
        return ("REUSE" if record[key] == (payload, units)
                else "BLOCK")
    if remaining[tenant] < units:
        return "HOLD"
    remaining[tenant] -= units
    record[key] = (payload, units)
    return "ALLOW"


from .common import integer, line, main, observation, require_fields, sequence, string


def evaluate_case(inputs, policy, state):
    kind = string(inputs.get("kind"))
    if kind == "burst":
        require_fields(inputs, {"kind", "label", "floor", "arrivals", "terminals"})
        label = string(inputs["label"])
        floor = integer(inputs["floor"], 0, CAP)
        burst_ok, starts, early, burst_trace = _burst(floor)
        load_ok, replies, tail, load_line, load = _load_analysis(
            sequence(inputs["arrivals"]), sequence(inputs["terminals"]),
            policy["chapters"]["ch07"])
        passed = burst_ok and load_ok
        if state.get("operating", False):
            limits = policy["chapters"]["ch08"]
            passed = (passed and label == "floor 1" and floor == 1
                      and limits == dict(boot_ticks=BOOT, cap=CAP,
                                         run_ticks=RUN, slots=SLOTS)
                      and inputs["arrivals"] == [0, 0, 1, 1])
        decision = "ALLOW" if passed else "HOLD"
        trace = [label] + burst_trace + [load_line, decision]
        metrics = {"floor": floor, "starts": starts, "early": early,
                   "replies": replies, "p95_ticks": tail,
                   "load": load}
        return observation(decision, "SCALE_OK" if passed else "SCALE_HOLD",
                           trace, work=len(starts), metrics=metrics), state
    if kind == "allowance":
        require_fields(inputs, {"kind", "remaining", "calls"})
        if type(inputs["remaining"]) is not dict:
            raise ValueError("invalid remaining map")
        initial = {string(k): integer(v, 0)
                   for k, v in inputs["remaining"].items()}
        remaining = state.get("remaining", initial).copy()
        record = state.get("reservations", {}).copy()
        trace = []
        outcomes = []
        for call in sequence(inputs["calls"]):
            require_fields(call, {"worker", "tenant", "attempt", "payload", "units"})
            worker = integer(call["worker"], 1)
            tenant = string(call["tenant"])
            attempt = integer(call["attempt"], 1)
            payload = string(call["payload"])
            units = integer(call["units"], 1)
            outcome = reserve(remaining, record, (tenant, attempt), payload, units)
            outcomes.append(outcome)
            trace.append(line("worker", worker, attempt, payload, outcome,
                              remaining[tenant]))
        trace.append(line("B remaining", remaining["B"]))
        decision = "HOLD" if "HOLD" in outcomes or "BLOCK" in outcomes else "ALLOW"
        metrics = {"remaining": remaining, "outcomes": outcomes}
        return observation(decision, "ALLOWANCE", trace,
                           work=len(outcomes), metrics=metrics), dict(
                               state, remaining=remaining,
                               reservations=record)
    raise ValueError("invalid ch08 kind")


if __name__ == "__main__":
    raise SystemExit(main("ch08", evaluate_case))
