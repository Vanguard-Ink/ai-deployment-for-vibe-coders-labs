"""Original Book 06 ch07 intake control for the standalone replay."""

import hashlib

SUPPLIER = "vendor-A"
PINS = {
    (SUPPLIER, "r7"): (
        "0d91b6dc9cea5506078c5386df5cfe4c0"
        "d2a22208484374fa3b0b312d6a3bcff", "A6"),
    (SUPPLIER, "r8"): (
        "9eaac46b84a379e4fbb9b426bcd6fd46d4"
        "7170a5ae029573689edf65877560f2", "A8"),
    (SUPPLIER, "r9"): (
        "e0819fb0bf0c1ee7ae6d6b944a0082838"
        "4274ad138ee1ebedbfe998c6ce243b7", "A7"),
}
REVIEWED = {("A", "support", "R1"): 14}
BUNDLES = (
    ("r7", b"A6,A,support,R1,28\n"),
    ("r8", b"A8,A,support,R1,28\n"),
    ("r9", b"A7,A,support,R1,14\n"),
)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def parse_row(raw):
    text = raw.decode("ascii")
    if not text.endswith("\n") or text.count("\n") != 1:
        raise ValueError("ROW")
    part = text[:-1].split(",")
    if len(part) != 5 or not all(part):
        raise ValueError("FIELDS")
    if not part[4].isdigit() or len(part[4]) > 3:
        raise ValueError("DAYS")
    days = int(part[4])
    if not 1 <= days <= 365:
        raise ValueError("DAYS")
    return tuple(part[:4]) + (days,)


def baseline(raw):
    return (parse_row(raw),)


def admit(supplier, revision, raw, pins=PINS,
          reviewed=REVIEWED):
    pin = pins.get((supplier, revision))
    if pin is None:
        return "BLOCK", "UNPINNED", ()
    if type(raw) is not bytes or digest(raw) != pin[0]:
        return "BLOCK", "DIGEST", ()
    try:
        row = parse_row(raw)
    except ValueError:
        return "BLOCK", "SCHEMA", ()
    if row[0] != pin[1]:
        return "BLOCK", "ID", ()
    if reviewed.get(row[1:4]) != row[4]:
        return "HOLD", "FACT", ()
    return "ALLOW", "REVIEWED", (row,)


from .common import as_tuple, observed


def evaluate_case(case, policy, state):
    t = case["trusted"]
    supplier, rev = t["supplier"], t["revision"]
    raw = case["proposal"].encode("ascii")
    pins = {(s, r): (v["digest"], v["chunk"])
            for s, revisions in policy["delivery_pins"].items()
            for r, v in revisions.items()}
    reviewed = {tuple(row[:3]): row[3]
                for row in policy["reviewed_facts"]}
    if t["pin_override"]:
        pins[(supplier, rev)] = (digest(raw), "A7")
    if t["no_review"]:
        reviewed = {}
    if state["mode"] == "old":
        result = "ALLOW", "UNCHECKED", baseline(raw)
    else:
        result = admit(supplier, rev, raw, pins, reviewed)
    audit = (supplier, rev)
    if not case["id"].startswith("ch11-"):
        pin = pins.get((supplier, rev), ("NONE", None))
        audit += (pin[0][:8], digest(raw)[:8])
    return observed(result, audit=audit)
