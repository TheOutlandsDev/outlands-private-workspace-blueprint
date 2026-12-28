"""Review a fictional ingress certificate rotation from recorded metadata."""

import hashlib
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "both_instances_report_rotated_revision": (
        "pass", {"edge-amber": "expected_revision", "edge-blue": "expected_revision"}
    ),
    "one_instance_reports_previous_revision": (
        "blocked", {"edge-amber": "expected_revision", "edge-blue": "previous_revision"}
    ),
    "one_instance_observation_is_stale": (
        "hold", {"edge-amber": "expected_revision", "edge-blue": "observation_outside_review_window"}
    ),
}


def review_instance(plan, observations, instance, now):
    records = [
        record for record in observations
        if isinstance(record, dict)
        and record.get("instance") == instance
        and record.get("hostname") == plan["hostname"]
        and record.get("observer") == plan["observer"]
    ]
    if len(records) != 1:
        return "observation_missing_or_ambiguous"
    record = records[0]
    observed_at = record.get("observed_at")
    if (
        type(observed_at) is not int
        or observed_at < plan["rotation_at"]
        or not 0 <= now - observed_at <= plan["max_age_seconds"]
    ):
        return "observation_outside_review_window"
    revision = record.get("certificate_revision")
    if revision == plan["expected_revision"]:
        return "expected_revision"
    if revision == plan["previous_revision"]:
        return "previous_revision"
    return "certificate_revision_unverified"


def preview(plan, observations, now):
    results = {
        instance: review_instance(plan, observations, instance, now)
        for instance in plan["instances"]
    }
    if "previous_revision" in results.values():
        return "blocked", results
    if results and all(result == "expected_revision" for result in results.values()):
        return "pass", results
    return "hold", results


def main():
    original = SEED.read_bytes()
    fixture_hash = hashlib.sha256(original).hexdigest()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], case["observations"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    if hashlib.sha256(SEED.read_bytes()).hexdigest() != fixture_hash:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "cases": [
            {"case": name, "decision": decision, "instances": instances}
            for name, (decision, instances) in outcomes.items()
        ],
        "fixture_sha256": fixture_hash,
        "fixture_hash_unchanged": True,
        "tls_connections": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
