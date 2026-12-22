"""Verified input, deterministic reporting, and CLI boundary."""

import argparse
import hashlib
import json
import re
import sys
from copy import deepcopy
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
FILENAMES = {"paper.json", "campaign.json", "policy.json"}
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
        validate_fixtures(data)
        return data
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise FixtureError("invalid or corrupt fixtures") from exc


def validate_fixtures(data):
    require_fields(data, {"paper", "campaign", "policy"})
    policy = data["policy"]
    require_fields(policy, {"schema", "revision", "bundle", "context", "chapters"})
    require_fields(policy["context"], {"platform", "gateway", "application", "tenant", "order", "source", "days"})
    for field, value in policy["context"].items():
        integer(value, 1) if field == "days" else string(value)
    string(policy["revision"])
    string(policy["bundle"])
    require_fields(policy["chapters"], CHAPTERS)
    if type(policy["schema"]) is not int or policy["schema"] != 1:
        raise FixtureError("invalid schema")
    for mode in ("paper", "campaign"):
        doc = data[mode]
        require_fields(doc, {"schema", "chapters"})
        if type(doc["schema"]) is not int or doc["schema"] != 1:
            raise FixtureError("invalid schema")
        require_fields(doc["chapters"], CHAPTERS)
        for chapter, spec in doc["chapters"].items():
            require_fields(spec, {"cases", "expected", "primary"})
            ids = []
            for case in sequence(spec["cases"]):
                require_fields(case, {"id", "variant", "inputs"})
                cid = string(case["id"])
                if not cid.startswith(chapter + "-") or cid in ids:
                    raise FixtureError("invalid assignment")
                ids.append(cid)
                string(case["variant"])
                if type(case["inputs"]) is not dict:
                    raise FixtureError("invalid input")
            require_fields(spec["expected"], ids)
            if not ids or spec["primary"] not in ids:
                raise FixtureError("invalid primary assignment")
            for expected in spec["expected"].values():
                require_fields(expected, {"decision", "trace"})
                if expected["decision"] not in DECISIONS:
                    raise FixtureError("invalid decision")
                if any(type(line) is not str for line in sequence(expected["trace"])):
                    raise FixtureError("invalid trace")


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
    for case in spec["cases"]:
        cid = case["id"]
        result, _ = evaluator(deepcopy(case["inputs"]),
                              deepcopy(policy), {})
        expected = spec["expected"][cid]
        if (result["decision"] != expected["decision"]
                or result["trace"] != expected["trace"]):
            mismatches.append(cid)
        rows.append(dict(id=cid, variant=case["variant"],
                         revision=policy["revision"],
                         expected=expected["decision"], **result))
    primary = next(row for row in rows if row["id"] == spec["primary"])
    return dict(schema=1, chapter=chapter, mode=mode,
                policy=policy["revision"], bundle_id=policy["bundle"],
                scenario=mode, assignments=[case["id"] for case in spec["cases"]],
                rows=rows, mismatches=mismatches,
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
    sys.stdout.write(output)
    return 0
