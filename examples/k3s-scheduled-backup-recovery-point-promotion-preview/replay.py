"""Review fictional evidence for changing the default recovery point."""

from hashlib import sha256
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
SCOPE = ("recovery", "workload", "controller", "schedule", "run_slot", "run_id")
ARTIFACT = ("artifact_id", "sha256", "byte_count", "checkpoint")
EXPECTED = {
    "off_worker_restore_verified": ("pass", "ready_for_promotion_review", "fixture-point-current"),
    "off_worker_restore_missing": ("hold", "restore_receipt_missing", "fixture-point-prior"),
    "restore_used_worker_local_source": ("blocked", "restore_read_from_wrong_location", "fixture-point-prior"),
}


def matches(expected, receipt, keys):
    return all(receipt.get(key) == expected[key] for key in keys)


def within(tick, earliest, latest):
    return type(tick) is int and earliest <= tick <= latest


def assess(plan, run, copy, restore):
    previous = plan["current_default"]
    fallback = previous["recovery_point"]
    now = plan["reviewed_at"]
    finished = run.get("finished_at")
    if (not matches(plan, run, SCOPE) or run.get("source") != plan["writer"]
            or run.get("trigger") != "scheduled" or run.get("outcome") != "verified"
            or not within(finished, plan["run_slot"], now)):
        return "hold", "scheduled_backup_unverified", fallback

    checkpoint = run.get("checkpoint")
    if (type(checkpoint) is not int or checkpoint != plan["expected_checkpoint"]
            or checkpoint <= previous["checkpoint"]):
        return "blocked", "candidate_checkpoint_unverified", fallback
    candidate = run.get("recovery_point")
    if not isinstance(candidate, str) or not candidate or candidate == fallback:
        return "hold", "candidate_identity_unverified", fallback
    artifact_id = run.get("artifact_id")
    digest = run.get("sha256")
    byte_count = run.get("byte_count")
    if (not isinstance(artifact_id, str) or not artifact_id
            or not isinstance(digest, str) or len(digest) != 64
            or any(char not in "0123456789abcdef" for char in digest)
            or type(byte_count) is not int or byte_count <= 0):
        return "hold", "artifact_identity_unverified", fallback

    copied_at = copy.get("completed_at")
    destination = plan["off_worker_location"]
    copy_id = copy.get("copy_id")
    if (not matches(plan, copy, SCOPE) or copy.get("copied_from") != plan["worker_local_location"]
            or copy.get("destination") != destination or destination[0] == plan["writer"][0]
            or not within(copied_at, finished, now) or copy.get("outcome") != "verified"
            or not isinstance(copy_id, str) or not copy_id):
        return "hold", "off_worker_copy_unverified", fallback
    if not matches(run, copy, ARTIFACT):
        return "blocked", "copy_artifact_mismatch", fallback

    if restore is None:
        return "hold", "restore_receipt_missing", fallback
    if (not matches(plan, restore, SCOPE) or restore.get("copy_id") != copy_id
            or not within(restore.get("completed_at"), copied_at, now)):
        return "hold", "restore_receipt_unverified", fallback
    read_from = restore.get("read_from")
    if not isinstance(read_from, list) or len(read_from) != 2:
        return "hold", "restore_source_unverified", fallback
    if read_from != destination:
        return "blocked", "restore_read_from_wrong_location", fallback
    if not matches(run, restore, ARTIFACT) or restore.get("outcome") != "verified":
        return "blocked", "restore_result_unverified", fallback
    return "pass", "ready_for_promotion_review", candidate


def main():
    original = SEED.read_bytes()
    seed = json.loads(original)
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = assess(seed["plan"], seed["run"], seed["copy"], seed["restores"].get(case["restore"]))

    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded promotion outcomes: {outcomes}")
    if SEED.read_bytes() != original:
        raise SystemExit("Fixture bytes changed during replay")

    print(json.dumps({
        "result": "PASS",
        "reviewed_at": seed["plan"]["reviewed_at"],
        "catalog_default": seed["plan"]["current_default"]["recovery_point"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason, "recommended_default": recommendation}
            for name, (decision, reason, recommendation) in outcomes.items()
        ],
        "fixture_sha256": sha256(original).hexdigest(),
        "fixture_hash_unchanged": True,
        "live_copies": 0,
        "live_restores": 0,
        "catalog_changes": 0,
        "deletions": 0,
        "live_storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
