"""Chapter 6 offline simulation (adapted from the manuscript)."""

JOBS = [("A", 4, 4), ("B", 4, 1), ("C", 4, 1)]
POOL = set(range(1, 5))
SLOTS = 2
MAX_SEQ = 8


def blocks(prompt, output):
    if (type(prompt) is not int or type(output) is not int
            or prompt < 0 or output <= 0):
        raise ValueError("invalid token count")
    return (prompt + output + 3) // 4


def schedule(mode, jobs, cancels=(), max_seq=MAX_SEQ):
    if mode not in ("fixed", "continuous"):
        raise ValueError("invalid schedule")
    if type(max_seq) is not int or max_seq <= 0:
        raise ValueError("invalid sequence limit")
    free = POOL.copy()
    queue, active, result, history = [], {}, {}, []
    spent = {}
    seen = set()
    for rid, prompt, output in jobs:
        if type(rid) is not str or not rid or rid in seen:
            raise ValueError("invalid request ID")
        seen.add(rid)
        spent[rid] = 0
        need = blocks(prompt, output)
        if prompt + output > max_seq or need > len(POOL):
            result[rid] = ("BLOCK", "-", 0)
        else:
            queue.append((rid, output, need))
    events = list(cancels)
    for tick, rid in events:
        if type(tick) is not int or tick < 0 or rid not in seen:
            raise ValueError("invalid cancel")

    def retire(rid, tick, reason):
        if rid in active:
            start, owned, left = active.pop(rid)
            if not free.isdisjoint(owned):
                raise ValueError("duplicate block release")
            free.update(owned)
            result[rid] = (reason, start, tick)

    tick = 0
    while True:
        for rid in list(active):
            if active[rid][2] == 0:
                retire(rid, tick, "DONE")
        for when, rid in events:
            if when == tick:
                retire(rid, tick, "CANCEL")
                for job in queue[:]:
                    if job[0] == rid:
                        queue.remove(job)
                        result[rid] = ("CANCEL", "-", tick)
        if mode == "continuous" or not active:
            while queue and len(active) < SLOTS:
                rid, output, need = queue[0]
                if need > len(free):
                    break
                queue.pop(0)
                owned = set(sorted(free)[:need])
                free.difference_update(owned)
                active[rid] = (tick, owned, output)

        all_blocks = list(free)
        for start, owned, left in active.values():
            all_blocks.extend(owned)
        if (set(all_blocks) != POOL or len(all_blocks) != len(POOL)
                or len(active) > SLOTS):
            raise ValueError("block or slot conservation failure")
        history.append((tick, "".join(active) or "-", len(free)))
        if not active and not queue:
            break
        for rid, (start, owned, left) in active.items():
            active[rid] = (start, owned, left - 1)
            spent[rid] += 1
        tick += 1
    if set(result) != seen or free != POOL:
        raise ValueError("unreconciled work or blocks")
    return result, history, spent


from .common import line, main, observation, require_fields


def evaluate_case(inputs, policy, state):
    require_fields(inputs, {"label", "mode", "jobs", "cancels"})
    label = inputs["label"]
    limits = policy["chapters"]["ch06"]
    max_seq = limits.get("max_seq", MAX_SEQ)
    result, history, spent = schedule(inputs["mode"], inputs["jobs"],
                                      inputs["cancels"], max_seq)
    if label == "cancel":
        trace = [line("cancel", "A", *result["A"], "work", spent["A"]),
                 line("cancel", "final-free", history[-1][2])]
    elif label == "oversize":
        trace = [line(label, "X", *result["X"])]
    else:
        trace = [line(label, "C", *result["C"])]
        trace.extend(line(*row) for row in history)
    decision = "BLOCK" if any(row[0] == "BLOCK" for row in result.values()) else "ALLOW"
    completed = [rid for rid, row in result.items() if row[0] == "DONE"]
    all_done = (len(completed) == len(inputs["jobs"])
                and all(spent[rid] == output for rid, _, output in inputs["jobs"]))
    if decision == "ALLOW" and label != "cancel" and not all_done:
        decision = "HOLD"
    if state.get("operating", False) and decision == "ALLOW":
        if (inputs["label"] != "continuous" or inputs["mode"] != "continuous"
                or not all_done or inputs["jobs"] != [list(job) for job in JOBS]
                or max_seq != MAX_SEQ or limits["blocks"] != len(POOL)
                or limits["slots"] != SLOTS or limits["tokens_per_block"] != 4):
            decision = "HOLD"
    return observation(decision, "SCHEDULE", trace, work=sum(spent.values()),
                       metrics={"results": result, "history": history, "spent_tokens": spent,
                                "final_free_blocks": history[-1][2],
                                "completed": completed, "all_done": all_done,
                                "max_seq": max_seq}), state


if __name__ == "__main__":
    raise SystemExit(main("ch06", evaluate_case))
