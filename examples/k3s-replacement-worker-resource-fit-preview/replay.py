"""Review CPU and memory request fit on a fictional replacement worker."""

import hashlib
import json
from pathlib import Path

SEED = Path(__file__).with_name("seed.json")
RESOURCES = ("cpu_millicores", "memory_mib")
EXPECTED = {
    "exact_fit": {
        "decision": "ready_for_review",
        "reason": "requests_fit",
        "remaining": {"cpu_millicores": 500, "memory_mib": 512},
        "shortfall": {},
    },
    "cpu_shortfall": {
        "decision": "blocked",
        "reason": "insufficient_allocatable",
        "remaining": {"cpu_millicores": 499, "memory_mib": 512},
        "shortfall": {"cpu_millicores": 1},
    },
    "stale_target_snapshot": {
        "decision": "hold",
        "reason": "snapshot_outside_replacement_window",
        "remaining": None,
        "shortfall": None,
    },
}


def hold(reason):
    return {"decision": "hold", "reason": reason, "remaining": None, "shortfall": None}


def preview(plan, observations, incoming_requests, now):
    targets = [node for node in observations if node["name"] == plan["name"]]
    if len(targets) != 1:
        return hold("target_observation_missing_or_ambiguous")

    target = targets[0]
    if target["uid"] != plan["approved_uid"]:
        return hold("replacement_identity_unverified")
    if target["ready"] is not True or target["schedulable"] is not True:
        return hold("replacement_unavailable_for_scheduling")

    observed_at = target["observed_at"]
    if (
        observed_at < plan["replacement_at"]
        or not 0 <= now - observed_at <= plan["max_age_seconds"]
    ):
        return hold("snapshot_outside_replacement_window")

    allocatable = target["allocatable"]
    assigned = target["assigned_requests"]
    if any(
        type(quantities.get(resource)) is not int or quantities[resource] < 0
        for quantities in (allocatable, assigned, incoming_requests)
        for resource in RESOURCES
    ):
        return hold("resource_quantities_unverified")

    remaining = {resource: allocatable[resource] - assigned[resource] for resource in RESOURCES}
    shortfall = {
        resource: incoming_requests[resource] - remaining[resource]
        for resource in RESOURCES
        if incoming_requests[resource] > remaining[resource]
    }
    return {
        "decision": "blocked" if shortfall else "ready_for_review",
        "reason": "insufficient_allocatable" if shortfall else "requests_fit",
        "remaining": remaining,
        "shortfall": shortfall,
    }


def main():
    original = SEED.read_bytes()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        observations = [*seed["peers"], case["target"]]
        outcomes[name] = preview(seed["replacement"], observations, seed["incoming_requests"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    fixture_sha = hashlib.sha256(original).hexdigest()
    unchanged = hashlib.sha256(SEED.read_bytes()).hexdigest() == fixture_sha
    if not unchanged:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "incoming_requests": seed["incoming_requests"],
        "cases": [{"case": name, **result} for name, result in outcomes.items()],
        "fixture_sha256": fixture_sha,
        "fixture_hash_unchanged": unchanged,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
