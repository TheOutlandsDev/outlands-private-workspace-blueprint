"""Check a fictional stateful recovery handoff against its ordered receipts."""

from hashlib import sha256
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
SCOPE = ("recovery", "controller", "workload", "lineage")
EXPECTED = {
    "complete_handoff": ("pass", "handoff_ready_for_review", None),
    "restore_from_another_recovery": ("hold", "receipt_scope_mismatch", "restore"),
    "restore_missing_accepted_update": ("blocked", "restore_missing_accepted_update", "restore"),
}


def check_handoff(plan, receipts):
    stages = (
        ("recovery_point", plan["original_writer"]),
        ("failover_readback", plan["replacement_writer"]),
        ("resync", plan["returning_writer"]),
        ("cutover", plan["returning_writer"]),
        ("backup", plan["returning_writer"]),
        ("restore", plan["returning_writer"]),
    )
    previous_time = plan["disrupted_at"]
    for stage, writer in stages:
        evidence = receipts.get(stage)
        if not isinstance(evidence, dict):
            return "hold", "receipt_missing", stage
        if any(evidence.get(key) != plan[key] for key in SCOPE):
            return "hold", "receipt_scope_mismatch", stage
        if evidence.get("writer") != writer:
            return "hold", "receipt_writer_mismatch", stage
        observed_at = evidence.get("observed_at")
        if type(observed_at) is not int or not previous_time < observed_at <= plan["reviewed_at"]:
            return "hold", "receipt_time_unverified", stage
        if type(evidence.get("checkpoint")) is not int or evidence["checkpoint"] < 0:
            return "hold", "receipt_checkpoint_unverified", stage
        previous_time = observed_at

    recovery_point = receipts["recovery_point"]
    readback = receipts["failover_readback"]
    resync = receipts["resync"]
    cutover = receipts["cutover"]
    backup = receipts["backup"]
    restore = receipts["restore"]

    if readback["checkpoint"] != recovery_point["checkpoint"]:
        return "hold", "recovery_point_readback_mismatch", "failover_readback"
    if readback["observed_at"] - plan["disrupted_at"] > plan["recovery_time_limit"]:
        return "blocked", "recovery_time_exceeded", "failover_readback"
    if resync.get("from_writer") != plan["replacement_writer"]:
        return "hold", "resync_source_unverified", "resync"
    if resync["checkpoint"] < readback["checkpoint"]:
        return "blocked", "resync_checkpoint_regressed", "resync"
    if cutover.get("from_writer") != plan["replacement_writer"]:
        return "hold", "outgoing_writer_unverified", "cutover"
    if cutover.get("outgoing_fenced") is not True:
        return "blocked", "outgoing_fence_unverified", "cutover"
    if cutover["checkpoint"] != resync["checkpoint"] + 1:
        return "hold", "cutover_checkpoint_unverified", "cutover"
    if backup["checkpoint"] < cutover["checkpoint"]:
        return "blocked", "backup_missing_accepted_update", "backup"
    artifact = backup.get("artifact")
    if not isinstance(artifact, str) or not artifact or restore.get("artifact") != artifact:
        return "hold", "restore_artifact_unverified", "restore"
    if restore.get("integrity_ok") is not True:
        return "blocked", "restore_integrity_unverified", "restore"
    if restore["checkpoint"] < cutover["checkpoint"]:
        return "blocked", "restore_missing_accepted_update", "restore"
    if restore["checkpoint"] != backup["checkpoint"]:
        return "blocked", "restore_checkpoint_mismatch", "restore"

    return "pass", "handoff_ready_for_review", None


def main():
    original = SEED.read_bytes()
    seed = json.loads(original)
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        receipts = {
            stage: evidence | case["receipt_changes"].get(stage, {})
            for stage, evidence in seed["receipts"].items()
        }
        outcomes[name] = check_handoff(seed["plan"], receipts)
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded handoff outcomes: {outcomes}")
    if SEED.read_bytes() != original:
        raise SystemExit("Fixture bytes changed during replay")

    print(json.dumps({
        "result": "PASS",
        "reviewed_at": seed["plan"]["reviewed_at"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason, "stage": stage}
            for name, (decision, reason, stage) in outcomes.items()
        ],
        "fixture_sha256": sha256(original).hexdigest(),
        "fixture_hash_unchanged": True,
        "closure_performed": False,
        "live_cutovers": 0,
        "live_backups": 0,
        "live_restores": 0,
        "live_storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
