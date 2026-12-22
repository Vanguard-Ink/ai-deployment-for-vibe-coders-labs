"""Verified input, deterministic reporting, and CLI boundary."""

import argparse
import hashlib
import json
import re
import sys
from copy import deepcopy
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
FILENAMES = {"paper.json", "campaign.json", "policy.json",
             "cases.json", "expected.json"}
CHAPTERS = {f"ch{i:02}" for i in range(1, 12)}
DECISIONS = {"ALLOW", "HOLD", "BLOCK", "PROMOTE", "HALT"}


class FixtureError(ValueError):
    """An invalid or unreadable fixture."""


def require_fields(value, fields):
    if type(value) is not dict or set(value) != set(fields):
        raise FixtureError("invalid fields")


def integer(value, minimum=0, maximum=None):
    if (type(value) is not int or value < minimum
            or (maximum is not None and value > maximum)):
        raise FixtureError("invalid integer")
    return value


def flag(value):
    if type(value) is not bool:
        raise FixtureError("invalid flag")
    return value


def sequence(value):
    if type(value) is not list:
        raise FixtureError("invalid sequence")
    return value


def string(value):
    if type(value) is not str or not value:
        raise FixtureError("invalid string")
    return value


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise FixtureError("duplicate key")
        result[key] = value
    return result


def _invalid_number(_):
    raise FixtureError("noninteger number")


def decode(raw):
    return json.loads(raw.decode("utf-8", errors="strict"),
                      object_pairs_hook=_pairs,
                      parse_float=_invalid_number,
                      parse_constant=_invalid_number)


def compact(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), allow_nan=False)


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def _read(path):
    if path.is_symlink() or not path.is_file():
        raise FixtureError("invalid fixture path")
    return path.read_bytes()


def load_fixtures(directory=None):
    """Verify all raw bytes before decoding any data fixture."""
    directory = FIXTURES if directory is None else Path(directory)
    try:
        if directory.is_symlink() or not directory.is_dir():
            raise FixtureError("invalid fixture directory")
        if {p.name for p in directory.iterdir()} != FILENAMES | {"manifest.json"}:
            raise FixtureError("unexpected fixture paths")
        manifest = decode(_read(directory / "manifest.json"))
        require_fields(manifest, {"schema", "files"})
        if type(manifest["schema"]) is not int or manifest["schema"] != 1:
            raise FixtureError("invalid schema")
        require_fields(manifest["files"], FILENAMES)
        raw = {}
        for name in sorted(FILENAMES):
            pin = manifest["files"][name]
            if type(pin) is not str or not re.fullmatch(r"[a-f0-9]{64}", pin):
                raise FixtureError("invalid digest")
            raw[name] = _read(directory / name)
            if sha256(raw[name]) != pin:
                raise FixtureError("fixture digest mismatch")
        data = {name[:-5]: decode(value) for name, value in raw.items()}
        hydrate_assignments(data)
        validate_fixtures(data)
        return data
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, RecursionError) as exc:
        raise FixtureError("invalid or corrupt fixtures") from exc


def hydrate_assignments(data):
    """Resolve ordered assignments against the independent case registry."""
    require_fields(data, {"paper", "campaign", "policy", "cases", "expected"})
    for name in ("cases", "expected"):
        require_fields(data[name], {"security", "deployment"})
        require_fields(data[name]["deployment"], {"paper", "campaign"})
    for mode in ("paper", "campaign"):
        registry = data["cases"]["deployment"][mode]
        answers = data["expected"]["deployment"][mode]
        require_fields(data[mode], {"schema", "chapters"})
        require_fields(data[mode]["chapters"], CHAPTERS)
        require_fields(registry, CHAPTERS)
        require_fields(answers, CHAPTERS)
        for chapter, spec in data[mode]["chapters"].items():
            require_fields(spec, {"assignments", "primary"})
            ids = sequence(spec["assignments"])
            require_fields(registry[chapter], ids)
            require_fields(answers[chapter], ids)
            spec["cases"] = [registry[chapter][cid] for cid in ids]
            spec["expected"] = answers[chapter]


OBSERVATION_FIELDS = {"decision", "reason", "trace", "metrics", "route",
                      "effects", "work", "tick", "audit"}
AUDIT_FIELDS = {"tenant", "request_id", "attempt_id", "receipt_ref", "action"}


def validate_observation(row):
    require_fields(row, OBSERVATION_FIELDS)
    if row["decision"] not in DECISIONS:
        raise FixtureError("invalid decision")
    string(row["reason"])
    string(row["route"])
    integer(row["work"])
    integer(row["tick"])
    sequence(row["effects"])
    if any(type(line) is not str for line in sequence(row["trace"])):
        raise FixtureError("invalid trace")
    if type(row["metrics"]) is not dict or type(row["audit"]) is not dict:
        raise FixtureError("invalid evidence")
    if set(row["audit"]) - AUDIT_FIELDS:
        raise FixtureError("unsafe audit field")
    for value in row["audit"].values():
        string(value)


def validate_policy_chapters(policy):
    chapters = policy["chapters"]
    fields = [
        {"tie_break"}, {"formats", "other_mib"},
        {"embedded_pin", "max_age", "min_battery", "min_mib", "ollama_pin", "revision"},
        {"pins", "previous"}, {"probe"}, {"blocks", "slots", "tokens_per_block"},
        {"max_p95_ticks", "required_replies", "window_ticks"},
        {"boot_ticks", "cap", "run_ticks", "slots"},
        {"limit_cents", "rate_cents", "window_ticks"},
        {"limit_cents", "max_p95_ticks", "policy"},
        {"stable_bundle", "stage_widths", "targets"},
    ]
    for n, expected in enumerate(fields, 1):
        require_fields(chapters[f"ch{n:02}"], expected)
    for chapter in ("ch06", "ch07", "ch08", "ch09"):
        for value in chapters[chapter].values():
            integer(value, 1)
    for field in ("limit_cents", "max_p95_ticks"):
        integer(chapters["ch10"][field], 1)
    string(chapters["ch10"]["policy"])
    string(chapters["ch11"]["stable_bundle"])
    if compact(chapters["ch11"]["stage_widths"]) != "[1,5,10]":
        raise FixtureError("invalid stage widths")
    require_fields(chapters["ch11"]["targets"], {"changed", "repaired"})
    def pin(value):
        if type(value) is not str or not re.fullmatch("[a-f0-9]{64}", value):
            raise FixtureError("invalid digest")
    def manifest(value):
        require_fields(value, {"image", "revision", "model", "tokenizer",
                               "prompt", "settings", "policy"})
        for k, v in value.items():
            pin(v) if k in {"image", "model", "prompt"} else string(v)
    for value in chapters["ch04"].values():
        manifest(value)
    for target in chapters["ch11"]["targets"].values():
        require_fields(target, {"manifest", "probe_version", "profile_id",
                                "case_id", "expected_id", "baseline_id",
                                "gate_evidence_id", "limits", "horizon_ticks"})
        manifest(target["manifest"])
        for field in ("profile_id", "case_id", "expected_id", "baseline_id", "gate_evidence_id"):
            pin(target[field])
        string(target["probe_version"])
        integer(target["horizon_ticks"], 1)
        require_fields(target["limits"], {"limit_cents", "max_p95_ticks", "policy"})
        integer(target["limits"]["limit_cents"], 1)
        integer(target["limits"]["max_p95_ticks"], 1)
        string(target["limits"]["policy"])


def validate_fixtures(data):
    from .security import validate_contract
    require_fields(data, {"paper", "campaign", "policy", "cases", "expected"})
    policy = data["policy"]
    require_fields(policy, {"schema", "revision", "bundle", "context",
                            "chapters", "security"})
    require_fields(policy["context"], {"platform", "gateway", "application", "tenant", "order", "source", "days"})
    for field, value in policy["context"].items():
        integer(value, 1) if field == "days" else string(value)
    string(policy["revision"])
    string(policy["bundle"])
    require_fields(policy["chapters"], CHAPTERS)
    validate_policy_chapters(policy)
    if type(policy["schema"]) is not int or policy["schema"] != 1:
        raise FixtureError("invalid schema")
    validate_contract(data["cases"]["security"], data["expected"]["security"],
                      policy["security"])
    for mode in ("paper", "campaign"):
        doc = data[mode]
        require_fields(doc, {"schema", "chapters"})
        if type(doc["schema"]) is not int or doc["schema"] != 1:
            raise FixtureError("invalid schema")
        require_fields(doc["chapters"], CHAPTERS)
        for chapter, spec in doc["chapters"].items():
            require_fields(spec, {"assignments", "cases", "expected", "primary"})
            ids = []
            for case in sequence(spec["cases"]):
                require_fields(case, {"id", "variant", "inputs", "sequence_id"})
                cid = string(case["id"])
                if not cid.startswith(chapter + "-") or cid in ids:
                    raise FixtureError("invalid assignment")
                ids.append(cid)
                string(case["variant"])
                string(case["sequence_id"])
                if type(case["inputs"]) is not dict:
                    raise FixtureError("invalid input")
            if ids != spec["assignments"]:
                raise FixtureError("assignment order mismatch")
            require_fields(spec["expected"], ids)
            if not ids or spec["primary"] not in ids:
                raise FixtureError("invalid primary assignment")
            for expected in spec["expected"].values():
                validate_observation(expected)


def line(*values):
    return " ".join(str(value) for value in values)


def observation(decision, reason, trace, *, metrics=None, route="-",
                effects=(), work=0, tick=0, audit=None):
    """A computed result, independent of expected results."""
    return dict(decision=decision, reason=reason, trace=trace,
                metrics=metrics or {}, route=route, effects=list(effects),
                work=work, tick=tick, audit=audit or {})


def run_chapter(chapter, mode, fixtures, evaluator):
    policy = fixtures["policy"]
    spec = fixtures[mode]["chapters"][chapter]
    rows, mismatches = [], []
    states = {}
    for case in spec["cases"]:
        cid = case["id"]
        state = states.setdefault(case["sequence_id"], {})
        if chapter == "ch11":
            state = dict(state, security_cases=fixtures["cases"]["security"],
                         security_expected=fixtures["expected"]["security"])
        result, next_state = evaluator(deepcopy(case["inputs"]),
                                       deepcopy(policy), deepcopy(state))
        states[case["sequence_id"]] = next_state
        if result is None:
            result = observation("HOLD", "MISSING_OBSERVATION", [])
        expected = spec["expected"][cid]
        validate_observation(result)
        # Canonical JSON compares nested types and preserves effect order.
        if compact(result) != compact(expected):
            mismatches.append(cid)
        rows.append(dict(id=cid, variant=case["variant"],
                         revision=policy["revision"],
                         expected=expected["decision"], **result))
    primary = next(row for row in rows if row["id"] == spec["primary"])
    return dict(schema=1, chapter=chapter, mode=mode,
                policy=policy["revision"],
                bundle_id=primary["metrics"].get("bundle_id", policy["bundle"]),
                scenario=mode, primary=primary["id"],
                assignments=spec["assignments"], rows=rows,
                mismatches=mismatches,
                decision="HOLD" if mismatches else primary["decision"])


def render_text(report):
    return "\n".join(line for row in report["rows"] for line in row["trace"]) + "\n"


def main(chapter, evaluator, argv=None):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--case", choices=("paper", "campaign"), default="paper")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = run_chapter(chapter, args.case, load_fixtures(), evaluator)
        output = compact(report) + "\n" if args.json else render_text(report)
    except (FixtureError, ValueError, TypeError, KeyError, IndexError, OverflowError):
        print("invalid fixture or input", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(output.encode("utf-8"))
    return 0
