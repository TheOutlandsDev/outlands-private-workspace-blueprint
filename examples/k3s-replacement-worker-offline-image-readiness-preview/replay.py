"""Review fictional image cache evidence for a K3s replacement worker."""

import hashlib
import json
from pathlib import Path

SEED = Path(__file__).with_name("seed.json")
IMAGE_FIELDS = ("repository", "digest", "platform")
EXPECTED = {
    "pinned_image_present": ("ready_for_review", "pinned_image_cached", True),
    "older_digest_on_target": ("blocked", "pinned_image_absent", False),
    "stale_target_inventory": ("hold", "inventory_outside_replacement_window", None),
}


def preview(plan, observations, workload, now):
    if workload["image_pull_policy"] != "Never":
        return "hold", "offline_pull_policy_unverified", None

    targets = [node for node in observations if node["name"] == plan["name"]]
    if len(targets) != 1:
        return "hold", "target_inventory_missing_or_ambiguous", None

    target = targets[0]
    if target["uid"] != plan["approved_uid"]:
        return "hold", "replacement_identity_unverified", None

    observed_at = target["observed_at"]
    if (
        observed_at < plan["replacement_at"]
        or not 0 <= now - observed_at <= plan["max_age_seconds"]
    ):
        return "hold", "inventory_outside_replacement_window", None
    if target["inventory_complete"] is not True:
        return "hold", "target_inventory_incomplete", None

    required = workload["image"]
    for cached in target["images"]:
        if all(cached[field] == required[field] for field in IMAGE_FIELDS):
            return "ready_for_review", "pinned_image_cached", True
    return "blocked", "pinned_image_absent", False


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
        "image_pull_policy": seed["workload"]["image_pull_policy"],
        "required_image": seed["workload"]["image"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason, "image_present_on_target": present}
            for name, (decision, reason, present) in outcomes.items()
        ],
        "fixture_sha256": fixture_sha,
        "fixture_hash_unchanged": unchanged,
        "image_pulls_performed": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
