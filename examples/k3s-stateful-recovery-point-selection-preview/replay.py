"""Choose a fictional recovery point using recorded checkpoint and restore evidence."""

import hashlib
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "verified_point_at_five_minute_limit": ("pass", "within_recovery_window", "boundary-export", 300),
    "newest_verified_point_is_six_minutes_old": ("blocked", "recovery_window_exceeded", "older-export", 360),
    "newer_candidate_has_unverified_restore_evidence": (
        "hold", "restore_receipt_unverified", "newer-export", None
    ),
}


def checkpoint_times_valid(snapshot, failover_at):
    through = snapshot.get("covered_through")
    captured = snapshot.get("captured_at")
    return type(through) is int and type(captured) is int and 0 <= through <= captured <= failover_at


def receipt_matches(plan, snapshot, receipt, now):
    observed = receipt.get("observed_at")
    return (
        receipt.get("observer") == plan["observer"]
        and receipt.get("snapshot") == snapshot["id"]
        and receipt.get("checkpoint") == snapshot["checkpoint"]
        and receipt.get("lineage") == plan["lineage"]
        and receipt.get("covered_through") == snapshot["covered_through"]
        and receipt.get("replacement") == plan["replacement"]
        and receipt.get("result") == "verified"
        and type(observed) is int
        and snapshot["captured_at"] <= observed <= now
    )


def preview(plan, inventory, receipts, now):
    observed = inventory.get("observed_at")
    failover_at = plan["failover_at"]
    if (
        inventory.get("complete") is not True
        or inventory.get("observer") != plan["observer"]
        or inventory.get("source") != plan["source"]
        or type(observed) is not int
        or observed < failover_at
        or not 0 <= now - observed <= plan["inventory_max_age_seconds"]
    ):
        return "hold", "inventory_unverified", None, None

    snapshots = inventory["snapshots"]
    if not snapshots:
        return "hold", "no_recovery_candidates", None, None
    if any(
        not isinstance(snapshot, dict)
        or snapshot.get("source") != plan["source"]
        or not checkpoint_times_valid(snapshot, failover_at)
        or not isinstance(snapshot.get("id"), str) or not snapshot["id"]
        for snapshot in snapshots
    ):
        return "hold", "candidate_inventory_unverified", None, None

    newest = max(snapshot["covered_through"] for snapshot in snapshots)
    candidates = [snapshot for snapshot in snapshots if snapshot["covered_through"] == newest]
    if len(candidates) != 1:
        return "hold", "newest_checkpoint_ambiguous", None, None
    selected = candidates[0]
    snapshot_id = selected["id"]
    if sum(snapshot["id"] == snapshot_id for snapshot in snapshots) != 1:
        return "hold", "snapshot_id_ambiguous", snapshot_id, None
    if (
        selected.get("lineage") != plan["lineage"]
        or not isinstance(selected.get("checkpoint"), str) or not selected["checkpoint"]
    ):
        return "hold", "checkpoint_lineage_unverified", snapshot_id, None

    matching = [receipt for receipt in receipts if receipt.get("snapshot") == snapshot_id]
    if len(matching) != 1 or not receipt_matches(plan, selected, matching[0], now):
        return "hold", "restore_receipt_unverified", snapshot_id, None
    gap = failover_at - newest
    if gap > plan["max_recovery_gap_seconds"]:
        return "blocked", "recovery_window_exceeded", snapshot_id, gap
    return "pass", "within_recovery_window", snapshot_id, gap


def main():
    original = SEED.read_bytes()
    fixture_hash = hashlib.sha256(original).hexdigest()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], case["inventory"], case["restore_receipts"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    if hashlib.sha256(SEED.read_bytes()).hexdigest() != fixture_hash:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason,
             "candidate_snapshot_id": snapshot_id, "recovery_gap_seconds": gap}
            for name, (decision, reason, snapshot_id, gap) in outcomes.items()
        ],
        "fixture_sha256": fixture_hash,
        "fixture_hash_unchanged": True,
        "live_restores": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
