"""Chapter 4 offline simulation (adapted from the manuscript)."""

import hashlib
import json


def digest(data):
    return hashlib.sha256(data).hexdigest()


PINS = dict(
    image="f1a7e2ac0649d119c72320bad4e88c118"
          "f12d526bc13a4b3de24e980b8794e3d",
    revision="M1",
    model="ba7816bf8f01cfea414140de5dae2223"
          "b00361a396177a9cb410ff61f20015ad",
    tokenizer="T1",
    prompt="fc9eb607c91880dc0f55b213fda2a4ce"
           "801e8fda2c2239bc2d4020d6e697a87c",
    settings="max_seq=8",
    policy="R1",
)
LABELS = ("quaypilot:serve", "support:approved")
RESOLVED = dict(
    image="f1a7e2ac0649d119c72320bad4e88c118"
          "f12d526bc13a4b3de24e980b8794e3d",
    revision="M1", tokenizer="T1",
    prompt="fc9eb607c91880dc0f55b213fda2a4ce"
           "801e8fda2c2239bc2d4020d6e697a87c",
    settings="max_seq=8", policy="R1",
)


def resolve(labels, catalog, data):
    if labels != LABELS or type(data) is not bytes:
        raise ValueError("invalid source")
    if type(catalog) is not dict or set(catalog) != set(RESOLVED):
        raise ValueError("invalid fields")
    if any(type(v) is not str or not v for v in catalog.values()):
        raise ValueError("invalid value")
    return dict(catalog, model=digest(data))


def manifest_bytes(manifest):
    raw = json.dumps(manifest, sort_keys=True,
                     separators=(",", ":"), ensure_ascii=True)
    return raw.encode("utf-8")


def bundle_id(manifest):
    return digest(manifest_bytes(manifest))


def check(manifest, pins):
    if set(manifest) != set(pins):
        raise ValueError("invalid manifest fields")
    if any(type(v) is not str or not v
           for v in manifest.values()):
        raise ValueError("invalid manifest value")
    for k in ("image", "model", "prompt"):
        v = manifest[k]
        if len(v) != 64 or any(c not in "0123456789abcdef"
                              for c in v):
            raise ValueError("invalid digest")
    changed = [k for k in sorted(pins)
               if manifest[k] != pins[k]]
    if changed:
        return "BLOCK", ",".join(changed)
    return "ALLOW", "load"


from .common import line, main, observation, require_fields, string


def evaluate_case(inputs, policy, state):
    require_fields(inputs, {"label", "catalog", "data", "overrides"})
    label = string(inputs["label"])
    pins = policy["chapters"]["ch04"]["pins"]
    manifest = resolve(LABELS, inputs["catalog"], inputs["data"].encode("utf-8"))
    decision, reason = check(manifest, pins)
    require_fields(inputs["overrides"], set(inputs["overrides"]) & set(pins))
    # The resolved manifest is the evidence. An override can never
    # replace a field calculated from the final bytes or catalog.
    if inputs["overrides"]:
        decision, reason = "BLOCK", "OVERRIDE"
    if manifest["policy"] != policy["revision"]:
        decision, reason = "BLOCK", "policy"
    if state.get("operating", False) and label != "sealed":
        decision, reason = "HOLD", "DEMO_ONLY"
        trace = [line(label, decision, reason)]
    elif label == "naive":
        decision, reason = "ALLOW", "UNCHECKED"
        trace = [line(label, "LOAD", manifest["revision"])]
    elif label == "addressable":
        previous = policy["chapters"]["ch04"]["previous"]
        check(previous, pins)
        records = {bundle_id(row): manifest_bytes(row) for row in (previous, manifest)}
        trace = [line(label, "P", "S", len(records))]
        if len(records) != 2:
            decision, reason = "HOLD", "PREDECESSOR"
    else:
        trace = [line(label, decision, reason)]
    return observation(decision, reason, trace,
                       effects=["load"] if decision == "ALLOW" else [],
                       metrics={"bundle_id": bundle_id(manifest),
                                "manifest": manifest,
                                "revision": manifest["revision"]}), state


if __name__ == "__main__":
    raise SystemExit(main("ch04", evaluate_case))
