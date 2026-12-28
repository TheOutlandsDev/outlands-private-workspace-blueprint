"""Review post-failover durability from fictional storage evidence."""

import hashlib
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "acknowledged_update_survives_restart": ("pass", "checkpoint_and_update_read_back"),
    "acknowledged_update_lost_after_restart": ("blocked", "acknowledged_update_missing"),
    "readback_belongs_to_former_writer": ("hold", "readback_identity_unverified"),
}


def scope_matches(plan, record):
    return all(record.get(key) == plan[key] for key in ("observer", "handoff", "worker", "workload", "volume"))


def valid_record(value):
    return (
        isinstance(value, dict)
        and type(value.get("sequence")) is int
        and isinstance(value.get("value"), str)
        and bool(value["value"])
    )


def preview(plan, evidence, now):
    stages = ("restore", "acknowledgment", "restart", "readback")
    records = [evidence.get(stage) for stage in stages]
    for stage, record in zip(stages, records):
        if not isinstance(record, dict):
            return "hold", f"{stage}_evidence_missing"
        if not scope_matches(plan, record):
            return "hold", f"{stage}_identity_unverified"

    restore, acknowledgment, restart, readback = records
    before = plan["pod_before_restart"]
    after = plan["pod_after_restart"]
    if restore.get("pod") != before or acknowledgment.get("pod") != before:
        return "hold", "writer_identity_unverified"
    if restart.get("previous_pod") != before or restart.get("pod") != after:
        return "hold", "restart_identity_unverified"
    if readback.get("pod") != after:
        return "hold", "readback_identity_unverified"

    observed = [record.get("observed_at") for record in records]
    if any(
        type(time) is not int or time < plan["failover_at"] or not 0 <= now - time <= plan["max_age_seconds"]
        for time in observed
    ):
        return "hold", "observations_outside_review_window"
    restored_at, acknowledged_at, restarted_at, read_at = observed
    if not restored_at <= acknowledged_at < restarted_at < read_at:
        return "hold", "observations_out_of_order"

    checkpoint = plan["checkpoint"]
    update = plan["update"]
    if restore.get("checkpoint") != checkpoint:
        return "hold", "restored_checkpoint_unverified"
    if acknowledgment.get("acknowledged") is not True or acknowledgment.get("update") != update:
        return "hold", "update_acknowledgment_unverified"

    restored = readback.get("checkpoint")
    latest = readback.get("latest")
    if not valid_record(restored) or not valid_record(latest):
        return "hold", "readback_records_unverified"
    if restored != checkpoint:
        return "blocked", "restored_checkpoint_differs"
    if latest != update:
        return "blocked", "acknowledged_update_missing" if latest == checkpoint else "acknowledged_update_differs"
    return "pass", "checkpoint_and_update_read_back"


def main():
    original = SEED.read_bytes()
    fixture_hash = hashlib.sha256(original).hexdigest()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], case["evidence"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    if hashlib.sha256(SEED.read_bytes()).hexdigest() != fixture_hash:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason}
            for name, (decision, reason) in outcomes.items()
        ],
        "fixture_sha256": fixture_hash,
        "fixture_hash_unchanged": True,
        "live_storage_operations": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
