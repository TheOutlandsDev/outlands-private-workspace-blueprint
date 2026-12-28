"""Review fictional startup and readiness evidence for a replacement Pod."""

import hashlib
import json
from pathlib import Path

SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "replacement_ready": ("ready_for_review", "replacement_pod_ready", 0),
    "running_not_ready": ("hold", "replacement_pod_not_ready", 0),
    "replacement_restart_backoff": ("blocked", "replacement_container_in_backoff", 3),
}


def preview(plan, snapshot, now):
    if snapshot["observer"] != plan["observer"]:
        return "hold", "pod_observer_unverified", None
    if (
        snapshot["observed_at"] < plan["replacement_at"]
        or not 0 <= now - snapshot["observed_at"] <= plan["max_age_seconds"]
    ):
        return "hold", "pod_snapshot_outside_replacement_window", None

    targets = [
        pod for pod in snapshot["pods"]
        if (pod["namespace"], pod["uid"]) == (plan["namespace"], plan["pod_uid"])
    ]
    if len(targets) != 1:
        return "hold", "replacement_pod_missing_or_ambiguous", None

    pod = targets[0]
    container = pod["application_container"]
    if pod["worker_uid"] != plan["worker_uid"] or container["name"] != plan["container_name"]:
        return "hold", "replacement_identity_unverified", None

    restart_count = container["restart_count"]
    if container["state"] == "Waiting" and container["reason"] == "CrashLoopBackOff":
        return "blocked", "replacement_container_in_backoff", restart_count
    if (
        pod["phase"] != "Running"
        or container["state"] != "Running"
        or container["started"] is not True
        or pod["ready"] is not True
    ):
        return "hold", "replacement_pod_not_ready", restart_count
    return "ready_for_review", "replacement_pod_ready", restart_count


def main():
    original = SEED.read_bytes()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], case["snapshot"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    fixture_sha = hashlib.sha256(original).hexdigest()
    unchanged = hashlib.sha256(SEED.read_bytes()).hexdigest() == fixture_sha
    if not unchanged:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "cases": [
            {
                "case": name,
                "decision": decision,
                "reason": reason,
                "observed_restart_count": restart_count,
            }
            for name, (decision, reason, restart_count) in outcomes.items()
        ],
        "fixture_sha256": fixture_sha,
        "fixture_hash_unchanged": unchanged,
        "restarts_performed": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
