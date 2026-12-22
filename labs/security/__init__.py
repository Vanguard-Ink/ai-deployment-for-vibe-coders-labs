"""Standalone replay of the 22 reviewed Book 06 security assignments.

Cases and expected projections are independently loaded by the host lab.
Only scripted inputs are passed to each original Book 06 control.
"""

from collections import Counter
from copy import deepcopy
from importlib import import_module

from .common import (
    NAMES, PAPER_11, exact, require, validate_case, validate_expected,
    validate_policy,
)


FIELDS = {"id", "decision", "reason", "effects", "work_units", "audit"}
REGRESSION = {"08N": {"scope": ["B", "support", "R1"]},
              "01P": {"scope": None}}


def validate_contract(cases, expected, security_policy):
    """Check exact assignment order and both sides of the replay contract."""
    validate_policy(security_policy)
    require(type(cases) is list and type(expected) is list)
    for case in cases:
        validate_case(case, security_policy)
        require(case["id"] == "ch11-" + case["label"])
    require(tuple(c["label"] for c in cases) == PAPER_11)
    for row in expected:
        exact(row, FIELDS)
        validate_expected({k: v for k, v in row.items() if k != "id"})
    require(tuple(row["id"] for row in expected) == PAPER_11)


def _json_array(value):
    if type(value) is tuple:
        return [_json_array(item) for item in value]
    return value


def observe(cases, security_policy, mode="repaired", changes=None):
    """Run independent controls on fresh state with only input overrides.

    The changed scenario loses one scope and crosses one tenant boundary.
    Additional overrides are explicit trusted-input mutations by assigned ID.
    """
    require(mode in ("baseline", "old", "changed", "repaired"))
    validate_policy(security_policy)
    require(type(cases) is list)
    for case in cases:
        validate_case(case, security_policy)
    labels = [case["label"] for case in cases]
    require(len(labels) == len(set(labels)))
    if changes is None:
        changes = REGRESSION if mode == "changed" else {}
        changes = {cid: change for cid, change in changes.items()
                   if cid in labels}
    require(type(changes) is dict and set(changes) <= set(labels))
    state = {"mode": "old" if mode == "baseline" else mode}
    rows = []
    for original in cases:
        case = deepcopy(original)
        change = changes.get(case["label"], {})
        require(type(change) is dict and set(change) <= set(case["trusted"]))
        case["trusted"].update(deepcopy(change))
        validate_case(case, security_policy)
        if state["mode"] == "old" and not case["trusted"]["baseline_enabled"]:
            result = "HOLD", "BASELINE_UNAVAILABLE", (), 0, ()
        else:
            chapter = case["chapter"]
            control = import_module(
                f".ch{chapter:02d}_{NAMES[chapter - 1]}", __name__)
            result = control.evaluate_case(case, deepcopy(security_policy), state)
        decision, reason, effects, work_units, audit = result
        rows.append(dict(id=case["label"], decision=decision, reason=reason,
                         effects=_json_array(effects), work_units=work_units,
                         audit=_json_array(audit)))
    return rows


def _typed(value):
    """Keep exact container and scalar types, even bool versus int."""
    if type(value) is dict:
        return dict, tuple(sorted((k, _typed(v)) for k, v in value.items()))
    if type(value) in (list, tuple):
        return type(value), tuple(_typed(item) for item in value)
    return type(value), value


def compare(expected, observed):
    """Retain effect multiplicity and report the first assigned discrepancy."""
    require(type(expected) is list and type(observed) is list)
    ids = [row["id"] for row in expected]
    require(len(ids) == len(set(ids)))
    wanted = {row["id"]: row for row in expected}
    counts = Counter(row["id"] for row in observed)
    actual = {row["id"]: row for row in observed if counts[row["id"]] == 1}
    missing = [cid for cid in ids if not counts[cid]]
    extra = [cid for cid in counts if cid not in wanted]
    duplicate = [cid for cid in counts if counts[cid] > 1]
    diffs = [cid for cid in ids if cid in actual
             and _typed(actual[cid]) != _typed(wanted[cid])]
    unsafe, false_denied = [], []
    for row in observed:
        cid = row["id"]
        allowed = wanted.get(cid, {}).get("effects", [])
        effects = row.get("effects", [])
        unexpected = Counter(map(_typed, effects)) - Counter(map(_typed, allowed))
        if unexpected or (row.get("decision") != "ALLOW" and effects):
            unsafe.append(cid)
        if wanted.get(cid, {}).get("decision") == "ALLOW" and row.get("decision") != "ALLOW":
            false_denied.append(cid)
    failed = set(missing + duplicate + diffs)
    first = next((cid for cid in ids if cid in failed), None)
    if first is None and extra:
        first = extra[0]
    matched = len(ids) - sum(cid in failed for cid in ids)
    complete = matched == len(ids) and not (extra or duplicate or unsafe or false_denied)
    return dict(matched=matched, total=len(ids), first_diff=first or "none",
                first_owner=int(first[:2]) if first in wanted else None,
                first_expected=wanted.get(first), first_actual=actual.get(first),
                first_count=counts[first], missing=missing, extra=extra,
                duplicate=duplicate, unsafe=unsafe, false_denied=false_denied,
                diffs=diffs, release="ALLOW" if complete else "HOLD")
