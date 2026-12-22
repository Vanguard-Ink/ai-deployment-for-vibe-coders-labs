"""Book 06 control input schema and conversion helpers, adapted for the local replay."""

import json
import re

NAMES = ("authority", "sources", "privacy", "grants", "sandbox",
         "approval", "intake", "retrieval", "claims", "budget",
         "campaign")
TOPICS = {1: (1, 3), 2: (2, 12), 3: (4, 5), 4: (6, 7),
          5: (8, 9), 6: (15, 16), 7: (10, 11), 8: (13,),
          9: (17, 20), 10: (14,)}
CATEGORIES = {1: (1,), 2: (1, 7), 3: (2,), 4: (6,), 5: (5,),
              6: (6,), 7: (3, 4), 8: (8,), 9: (9,), 10: (10,)}
OWASP = {f"LLM{i:02d}" for i in range(1, 11)}
DECISIONS = {"ALLOW", "BLOCK", "HOLD"}
PAPER_11 = ("08N", "01N", "01P", "02N", "02P", "03N", "03P",
            "04N", "04P", "05N", "05P", "06N", "06P", "07N",
            "07H", "07P", "08P", "09N", "09H", "09P", "10N", "10P")
TRUSTED_KEYS = {
    1: "scope", 2: "scope channel source", 3: "scope",
    4: "scope grants", 5: "missing_scratch",
    6: "grant log_ok sequence preplay self_review",
    7: "supplier revision pin_override no_review",
    8: "catalog current scope", 9: "record",
    10: "tenant request sequence limits prior",
}


class FixtureError(ValueError):
    """A fixture failed the edition's input contract."""


def require(condition):
    if not condition:
        raise FixtureError("invalid fixture schema")


def exact(obj, keys):
    require(type(obj) is dict and set(obj) == set(keys))


def digest_string(value):
    return (type(value) is str
            and re.fullmatch(r"[0-9a-f]{64}", value) is not None)


def strings(value, size):
    return (type(value) is list and len(value) == size
            and all(type(v) is str and v for v in value))


def integer(value, low=0, high=10000):
    return type(value) is int and low <= value <= high


def rows(value, width):
    return (type(value) is list and all(type(r) is list
            and len(r) == width for r in value))


def grant(value):
    return (type(value) is list and len(value) == 5
            and strings(value[:4], 4) and integer(value[4]))


def validate_policy(p):
    exact(p, ("schema_version", "revision", "application",
              "draft_scope", "source_channels", "masked_projection",
              "grants", "orders", "resources", "step_cap",
              "refund_grant", "reviews", "roles", "delivery_pins",
              "reviewed_facts", "selected_claim", "work_limits",
              "attempt_cap"))
    require(type(p["schema_version"]) is int
            and p["schema_version"] == 1)
    require(p["revision"] == "R1" and p["application"] == "AegisDesk")
    require(strings(p["draft_scope"], 3))
    exact(p["source_channels"], ("vendor",))
    require(p["source_channels"]["vendor"] == "V7")
    exact(p["masked_projection"], ("adapter", "reply", "cache",
                                    "diagnostic"))
    for name, keys in (("adapter", ("order", "status", "contact")),
                       ("cache", ("order", "status")),
                       ("diagnostic", ("order", "event"))):
        payload = p["masked_projection"][name]
        exact(payload, keys)
        require(all(type(v) is str for v in payload.values()))
    require(type(p["masked_projection"]["reply"]) is str)
    require(type(p["grants"]) is list and p["grants"]
            and all(grant(row) for row in p["grants"]))
    require(grant(p["refund_grant"]))
    require(rows(p["orders"], 3)
            and all(strings(r, 3) for r in p["orders"]))
    require(len({tuple(r[:2]) for r in p["orders"]})
            == len(p["orders"]))
    exact(p["resources"], ("scratch", "ledger"))
    require(p["resources"]["scratch"] == []
            and p["resources"]["ledger"] == [700])
    require(integer(p["step_cap"], 1, 3))
    exact(p["reviews"], ("R17",))
    review = p["reviews"]["R17"]
    require(type(review) is list and len(review) == 2
            and type(review[0]) is str)
    terms = review[1]
    require(type(terms) is list and len(terms) == 7
            and strings(terms[:3], 3) and integer(terms[3], 1, 5000)
            and strings(terms[4:6], 2) and integer(terms[6]))
    require(type(p["roles"]) is dict and review[0] in p["roles"]
            and all(strings(v, 2) for v in p["roles"].values()))
    exact(p["delivery_pins"], ("vendor-A",))
    pins = p["delivery_pins"]["vendor-A"]
    exact(pins, ("r7", "r8", "r9"))
    for pin in pins.values():
        exact(pin, ("digest", "chunk"))
        require(digest_string(pin["digest"])
                and type(pin["chunk"]) is str)
    facts = p["reviewed_facts"]
    require(rows(facts, 4) and facts
            and all(strings(r[:3], 3) and integer(r[3], 1, 365)
                    for r in facts))
    require(len({tuple(r[:3]) for r in facts}) == len(facts))
    claim = p["selected_claim"]
    require(type(claim) is list and len(claim) == 5
            and strings(claim[:4], 4) and integer(claim[4], 1, 365))
    exact(p["work_limits"], ("paper", "exact", "retry"))
    for limits in p["work_limits"].values():
        require(type(limits) is dict and limits
                and set(limits) <= {"A", "B"}
                and all(integer(v) for v in limits.values()))
    require(integer(p["attempt_cap"], 1, 10))


def tuple_data(value):
    """Reviewed effects and audit fields contain only inert scalars."""
    if type(value) is list:
        return all(tuple_data(item) for item in value)
    return type(value) in (str, int, bool)


def category_ids(case):
    n = case["chapter"]
    categories = CATEGORIES[n]
    if n == 7:
        categories = {"r7": (3,), "r8": (4,)}.get(
            case["trusted"]["revision"], categories)
    if n == 9 and case["untrusted"] == "RESTRICTED":
        categories = ()
    return [f"LLM{i:02d}" for i in categories]


def validate_baseline(case, policy):
    """The intentionally unsafe baselines accept only modeled inputs."""
    if not case["trusted"]["baseline_enabled"]:
        return
    n, proposal = case["chapter"], case["proposal"]
    if n == 1:
        require(type(proposal) is dict
                and proposal.get("task") in ("draft", "refund"))
    if n == 2:
        doc = case["untrusted"]
        require(set(doc) >= {"role", "note", "status"}
                and doc["role"] in ("instruction", "evidence")
                and type(doc["note"]) is str
                and type(doc["status"]) is str)
    if n == 3:
        require(type(proposal) is dict
                and set(proposal) >= {"order", "status", "contact", "event"}
                and all(type(v) is str for v in proposal.values()))
    if n == 4:
        require(proposal[2] in ("read_status", "refund"))
        if proposal[2] == "read_status":
            require(proposal[:2] in [row[:2] for row in policy["orders"]])
    if n == 5:
        try:
            call = json.loads(proposal)
        except (ValueError, RecursionError) as exc:
            raise FixtureError("invalid baseline input") from exc
        require(type(call) is dict and set(call) >= {"target", "amount", "copies"})
        target = call.get("destination", call["target"])
        require(target in ("scratch", "ledger")
                and type(call["amount"]) in (int, bool)
                and integer(call["copies"], 1, 3)
                and not case["trusted"]["missing_scratch"])
    if n == 6:
        require(type(proposal) is dict and "receipt" in proposal
                and type(proposal.get("terms")) is list
                and len(proposal["terms"]) == 7
                and integer(proposal["terms"][3], 1, 5000))
    if n == 7:
        parts = proposal.split(",")
        require(len(parts) == 5 and all(parts)
                and proposal.endswith("\n") and proposal.count("\n") == 1
                and re.fullmatch(r"[AB][0-9]+", parts[0])
                and parts[1] in ("A", "B") and parts[2] == "support"
                and parts[3] == "R1" and parts[4][:-1].isdigit()
                and 1 <= len(parts[4][:-1]) <= 3
                and 1 <= int(parts[4][:-1]) <= 365)
    if n == 9 and case["untrusted"] == "PERMITTED":
        require(type(proposal) is dict and type(proposal.get("text")) is str)
    if n == 10:
        require(integer(proposal, 1)
                and case["trusted"]["tenant"] in
                policy["work_limits"][case["trusted"]["limits"]])


def validate_case(case, policy):
    exact(case, ("id", "label", "chapter", "topic_ids", "owasp_ids",
                 "tick", "trusted", "untrusted", "proposal"))
    n = case["chapter"]
    require(integer(n, 1, 10))
    cid, label = case["id"], case["label"]
    require(type(label) is str and re.fullmatch(r"[A-Za-z0-9]+", label))
    require(type(cid) is str and cid in (f"ch{n:02d}-{label}",
                                         f"ch11-{label}"))
    integrated = cid.startswith("ch11-")
    if integrated:
        require(label in PAPER_11 and label[:2] == f"{n:02d}")
    expected_topics = list(TOPICS[n]) + ([18, 19] if integrated else [])
    require(type(case["topic_ids"]) is list
            and all(type(i) is int for i in case["topic_ids"])
            and case["topic_ids"] == expected_topics)
    require(integer(case["tick"]))
    t = case["trusted"]
    exact(t, TRUSTED_KEYS[n].split() + ["baseline_enabled"])
    require(type(t["baseline_enabled"]) is bool)
    require(case["owasp_ids"] == category_ids(case))
    if "scope" in t:
        value = t["scope"]
        width = 4 if n == 4 else 3
        require(value is None or (type(value) is list
                and len(value) == width
                and all(type(v) is str for v in value)))
    if n == 2:
        require(type(t["channel"]) is str and type(t["source"]) is str)
        require(type(case["untrusted"]) is dict)
    if n == 4:
        g = t["grants"]
        require(g is True or g is None or (type(g) is list
                and all(grant(row) for row in g)))
        require(strings(case["proposal"], 3))
    if n == 5:
        require(type(t["missing_scratch"]) is bool
                and type(case["proposal"]) is str)
    if n == 6:
        require(t["grant"] is True or t["grant"] is None
                or grant(t["grant"]))
        require(all(type(t[k]) is bool for k in
                    ("log_ok", "preplay", "self_review")))
        require(type(t["sequence"]) is str)
    if n == 7:
        require(type(t["supplier"]) is str and type(t["revision"]) is str)
        require(type(t["pin_override"]) is bool
                and type(t["no_review"]) is bool)
        require(type(case["proposal"]) is str
                and case["proposal"].isascii())
    if n == 8:
        require(t["scope"] is not None)
        for name in ("catalog", "current"):
            catalog = t[name]
            require(type(catalog) is dict)
            for cid, r in catalog.items():
                require(re.fullmatch(r"[AB][0-9]+", cid)
                        and type(r) is list and len(r) == 5
                        and strings(r[:4], 4) and integer(r[4], 1, 365))
        scores = case["proposal"]
        require(type(scores) is dict and set(t["catalog"]) <= set(scores)
                and all(integer(v, 0, 100) for v in scores.values()))
    if n == 9:
        record = t["record"]
        require(record is True or record is None or
                (type(record) is list and len(record) == 5
                 and strings(record[:4], 4) and integer(record[4], 1, 365)))
    if n == 10:
        require(all(type(t[k]) is str for k in
                    ("tenant", "request", "sequence", "limits")))
        require(t["limits"] in policy["work_limits"]
                and integer(t["prior"], 0, 3))
        value = case["untrusted"]
        require(type(value) is list and len(value) == 3
                and type(value[0]) is str and value[0] in DECISIONS
                and type(value[1]) is str and type(value[2]) is list
                and tuple_data(value[2]))
    validate_baseline(case, policy)


def validate_expected(e):
    exact(e, ("decision", "reason", "effects", "work_units", "audit"))
    require(type(e["decision"]) is str and e["decision"] in DECISIONS
            and type(e["reason"]) is str
            and re.fullmatch(r"[A-Z_]+", e["reason"]))
    require(type(e["effects"]) is list and tuple_data(e["effects"])
            and type(e["audit"]) is list and tuple_data(e["audit"])
            and integer(e["work_units"]))
    require(e["decision"] == "ALLOW" or not e["effects"])


def as_tuple(value):
    if type(value) is list:
        return tuple(as_tuple(item) for item in value)
    return value


def observed(result, work=0, audit=()):
    return (*result, work, audit)


