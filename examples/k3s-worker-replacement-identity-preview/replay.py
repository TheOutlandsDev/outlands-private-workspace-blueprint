"""Replay fictional K3s worker replacement decisions at the seeded clock."""

import hashlib
import json
from pathlib import Path

SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "approved_replacement": ("ready_for_review", "approved_replacement_ready"),
    "retired_identity_in_cache": ("hold", "retired_identity"),
    "unapproved_replacement": ("blocked", "unexpected_identity"),
}


def preview(plan, observations, now):
    target = [node for node in observations if node["name"] == plan["name"]]
    if len(target) != 1:
        return "hold", "target_observation_missing_or_ambiguous"

    node = target[0]
    if node["uid"] == plan["retired_uid"]:
        return "hold", "retired_identity"

    observed_at = node["observed_at"]
    if (
        observed_at < plan["replacement_at"]
        or not 0 <= now - observed_at <= plan["max_age_seconds"]
    ):
        return "hold", "observation_outside_replacement_window"
    if node["uid"] != plan["approved_uid"]:
        return "blocked", "unexpected_identity"
    if node["ready"] is not True:
        return "hold", "replacement_not_ready"
    return "ready_for_review", "approved_replacement_ready"


def main():
    original_hash = hashlib.sha256(SEED.read_bytes()).hexdigest()
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(
            seed["replacement"], [*seed["peers"], case["target"]], seed["now"]
        )
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    unchanged = hashlib.sha256(SEED.read_bytes()).hexdigest() == original_hash
    if not unchanged:
        raise SystemExit("Fixture bytes changed during replay")
    report = {
        "result": "PASS",
        "clock": seed["now"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason}
            for name, (decision, reason) in outcomes.items()
        ],
        "fixture_sha256": original_hash,
        "fixture_hash_unchanged": unchanged,
        "cluster_writes": 0,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
