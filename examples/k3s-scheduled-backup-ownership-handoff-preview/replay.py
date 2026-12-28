"""Review fictional evidence for the next backup after a writer handoff."""

from hashlib import sha256
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
SCOPE = ("recovery", "workload", "controller", "schedule", "next_run_at")
EXPECTED = {
    "current_path_only": ("pass", "backup_ownership_ready_for_review", 1),
    "former_path_evidence_stale": ("hold", "former_path_unverified", None),
    "both_paths_enabled": ("blocked", "overlapping_backup_paths", 2),
}


def verified_path(plan, receipt, worker):
    if not isinstance(receipt, dict) or receipt.get("worker") != worker:
        return False
    if any(receipt.get(key) != plan[key] for key in SCOPE):
        return False
    observed_at = receipt.get("observed_at")
    running_jobs = receipt.get("running_jobs")
    return (
        type(observed_at) is int
        and plan["handoff_at"] <= observed_at <= plan["reviewed_at"]
        and plan["reviewed_at"] - observed_at <= plan["max_age"]
        and type(receipt.get("enabled")) is bool
        and type(running_jobs) is int
        and running_jobs >= 0
    )


def assess(plan, current, former):
    if plan["reviewed_at"] >= plan["next_run_at"]:
        return "hold", "run_slot_elapsed", None
    if not verified_path(plan, current, plan["current_worker"]):
        return "hold", "current_path_unverified", None
    if not verified_path(plan, former, plan["former_worker"]):
        return "hold", "former_path_unverified", None

    enabled_paths = sum((current["enabled"], former["enabled"]))
    if enabled_paths == 2:
        return "blocked", "overlapping_backup_paths", enabled_paths
    if former["enabled"]:
        return "blocked", "former_path_enabled", enabled_paths
    if former["running_jobs"]:
        return "hold", "former_jobs_still_running", enabled_paths
    if not current["enabled"]:
        return "hold", "current_path_disabled", enabled_paths
    if (current.get("source_volume") != plan["current_volume"]
            or current.get("writer_generation") != plan["writer_generation"]):
        return "hold", "current_backup_source_unverified", enabled_paths
    return "pass", "backup_ownership_ready_for_review", enabled_paths


def main():
    original = SEED.read_bytes()
    seed = json.loads(original)
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = assess(
            seed["plan"], seed["current"], seed["former"] | case["former_changes"],
        )
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded backup ownership outcomes: {outcomes}")
    if SEED.read_bytes() != original:
        raise SystemExit("Fixture bytes changed during replay")

    print(json.dumps({
        "result": "PASS",
        "reviewed_at": seed["plan"]["reviewed_at"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason, "enabled_paths": enabled_paths}
            for name, (decision, reason, enabled_paths) in outcomes.items()
        ],
        "fixture_sha256": sha256(original).hexdigest(),
        "fixture_hash_unchanged": True,
        "jobs_started": 0,
        "schedule_changes": 0,
        "live_backups": 0,
        "live_storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
