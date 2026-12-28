"""Review fictional placement policy on the approved replacement worker."""

import hashlib
import json
from pathlib import Path

SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "matching_policy": {
        "decision": "ready_for_review",
        "reason": "policy_matches",
        "details": [],
    },
    "required_label_missing": {
        "decision": "blocked",
        "reason": "selector_mismatch",
        "details": ["workload-tier"],
    },
    "untolerated_taint": {
        "decision": "blocked",
        "reason": "untolerated_no_schedule",
        "details": ["maintenance=active"],
    },
}


def preview(plan, observations, workload, now):
    targets = [node for node in observations if node["name"] == plan["name"]]
    if len(targets) != 1:
        return {"decision": "hold", "reason": "target_observation_missing_or_ambiguous", "details": []}

    target = targets[0]
    if target["uid"] != plan["approved_uid"]:
        return {"decision": "hold", "reason": "replacement_identity_unverified", "details": []}

    observed_at = target["observed_at"]
    if (
        observed_at < plan["replacement_at"]
        or not 0 <= now - observed_at <= plan["max_age_seconds"]
    ):
        return {"decision": "hold", "reason": "policy_snapshot_outside_replacement_window", "details": []}
    if target["ready"] is not True or target["schedulable"] is not True:
        return {"decision": "hold", "reason": "replacement_unavailable_for_scheduling", "details": []}

    mismatched = sorted(
        key for key, value in workload["node_selector"].items()
        if target["labels"].get(key) != value
    )
    if mismatched:
        return {"decision": "blocked", "reason": "selector_mismatch", "details": mismatched}

    tolerated = {
        (rule["key"], rule["value"])
        for rule in workload["tolerations"]
        if rule["operator"] == "Equal" and rule["effect"] == "NoSchedule"
    }
    untolerated = sorted(
        f'{taint["key"]}={taint["value"]}'
        for taint in target["taints"]
        if taint["effect"] == "NoSchedule" and (taint["key"], taint["value"]) not in tolerated
    )
    if untolerated:
        return {"decision": "blocked", "reason": "untolerated_no_schedule", "details": untolerated}

    return {"decision": "ready_for_review", "reason": "policy_matches", "details": []}


def main():
    original = SEED.read_bytes()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        observations = [*seed["peers"], case["target"]]
        outcomes[name] = preview(seed["replacement"], observations, seed["workload"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    fixture_sha = hashlib.sha256(original).hexdigest()
    unchanged = hashlib.sha256(SEED.read_bytes()).hexdigest() == fixture_sha
    if not unchanged:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "cases": [{"case": name, **result} for name, result in outcomes.items()],
        "fixture_sha256": fixture_sha,
        "fixture_hash_unchanged": unchanged,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
