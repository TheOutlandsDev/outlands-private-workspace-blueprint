"""Verify fictional receipts for the first scheduled backup after handoff."""

from hashlib import sha256
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
SCOPE = ("recovery", "workload", "controller", "schedule", "run_slot")
EXPECTED = {
    "one_scheduled_backup": ("pass", "scheduled_backup_verified", ["fixture-run-current"]),
    "manual_backup_only": ("hold", "scheduled_completion_missing", []),
    "two_scheduled_runs": (
        "blocked", "multiple_scheduled_completions", ["fixture-run-current", "fixture-run-former"],
    ),
}


def in_scope(plan, receipt):
    return all(receipt.get(key) == plan[key] for key in SCOPE)


def artifact_matches(receipt, artifact):
    if not isinstance(artifact, dict):
        return False
    if any(artifact.get(key) != receipt.get(key) for key in (
        *SCOPE, "run_id", "artifact_id", "source", "checkpoint",
    )):
        return False

    captured_at = artifact.get("captured_at")
    payload = artifact.get("payload")
    if (type(captured_at) is not int
            or not receipt["started_at"] <= captured_at <= receipt["finished_at"]
            or not isinstance(payload, str) or not payload):
        return False
    data = payload.encode("utf-8")
    return len(data) == receipt.get("byte_count") and sha256(data).hexdigest() == receipt.get("sha256")


def assess(plan, capture, receipts, artifacts):
    successful = {}
    unverified = False
    for receipt in receipts:
        if not in_scope(plan, receipt) or receipt.get("trigger") != "scheduled":
            continue
        if receipt.get("outcome") != "success":
            continue
        run_id = receipt.get("run_id")
        start = receipt.get("started_at")
        finish = receipt.get("finished_at")
        if (not isinstance(run_id, str) or not run_id or type(start) is not int
                or type(finish) is not int or not plan["run_slot"] <= start <= finish <= plan["reviewed_at"]):
            unverified = True
            continue
        if successful.setdefault(run_id, receipt) != receipt:
            unverified = True

    run_ids = sorted(successful)
    if len(run_ids) > 1:
        return "blocked", "multiple_scheduled_completions", run_ids
    if (not in_scope(plan, capture) or capture.get("complete") is not True
            or capture.get("workers") != plan["expected_workers"]
            or capture.get("from_tick") != plan["run_slot"]
            or capture.get("through_tick") != plan["reviewed_at"]):
        return "hold", "run_capture_incomplete", run_ids
    if unverified:
        return "hold", "scheduled_completion_unverified", run_ids
    if not successful:
        return "hold", "scheduled_completion_missing", run_ids

    receipt = successful[run_ids[0]]
    if (receipt.get("source") != plan["current_writer"]
            or receipt.get("checkpoint") != plan["expected_checkpoint"]):
        return "hold", "scheduled_source_or_checkpoint_unverified", run_ids
    artifact_id = receipt.get("artifact_id")
    if (not isinstance(artifact_id, str) or not artifact_id
            or not artifact_matches(receipt, artifacts.get(artifact_id))):
        return "hold", "scheduled_artifact_unverified", run_ids
    return "pass", "scheduled_backup_verified", run_ids


def main():
    original = SEED.read_bytes()
    seed = json.loads(original)
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        receipts = [seed["receipts"][key] for key in case["receipts"]]
        outcomes[name] = assess(seed["plan"], seed["capture"], receipts, seed["artifacts"])

    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded backup run outcomes: {outcomes}")
    if SEED.read_bytes() != original:
        raise SystemExit("Fixture bytes changed during replay")

    print(json.dumps({
        "result": "PASS",
        "reviewed_at": seed["plan"]["reviewed_at"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason, "scheduled_run_ids": run_ids}
            for name, (decision, reason, run_ids) in outcomes.items()
        ],
        "fixture_sha256": sha256(original).hexdigest(),
        "fixture_hash_unchanged": True,
        "jobs_started": 0,
        "live_backups": 0,
        "live_restores": 0,
        "live_storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
