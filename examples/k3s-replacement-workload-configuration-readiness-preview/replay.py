"""Review required configuration references using fictional evidence."""

import hashlib
import json
from pathlib import Path

SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "required_references_present": ("ready_for_review", "required_references_verified", []),
    "required_secret_key_missing": (
        "blocked",
        "required_references_missing",
        [{"kind": "Secret", "name": "report-access", "key": "fixture-ticket"}],
    ),
    "stale_key_presence_snapshot": ("hold", "inventory_outside_freshness_window", None),
}


def preview(plan, workload, snapshot, now):
    if snapshot["observer"] != plan["observer"]:
        return "hold", "inventory_observer_unverified", None
    if not 0 <= now - snapshot["observed_at"] <= plan["max_age_seconds"]:
        return "hold", "inventory_outside_freshness_window", None

    namespace = workload["namespace"]
    if namespace not in snapshot["complete_namespaces"]:
        return "hold", "namespace_inventory_incomplete", None

    inventory = {}
    for obj in snapshot["objects"]:
        if obj["namespace"] != namespace:
            continue
        identity = (obj["kind"], obj["name"])
        if identity in inventory:
            return "hold", "ambiguous_object_inventory", None
        inventory[identity] = set(obj["keys"])

    missing = [
        reference
        for reference in workload["required_references"]
        if reference["key"] not in inventory.get((reference["kind"], reference["name"]), ())
    ]
    if missing:
        return "blocked", "required_references_missing", missing
    return "ready_for_review", "required_references_verified", []


def main():
    original = SEED.read_bytes()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], seed["workload"], case["snapshot"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    fixture_sha = hashlib.sha256(original).hexdigest()
    unchanged = hashlib.sha256(SEED.read_bytes()).hexdigest() == fixture_sha
    if not unchanged:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "workload_namespace": seed["workload"]["namespace"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason, "missing_references": missing}
            for name, (decision, reason, missing) in outcomes.items()
        ],
        "fixture_sha256": fixture_sha,
        "fixture_hash_unchanged": unchanged,
        "live_secret_reads": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
