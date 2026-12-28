"""Review fictional internal Service endpoint eligibility by client worker."""

import hashlib
import json
from pathlib import Path

SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "cluster_ready_backend": {
        "service-worker": ("eligible", "ready_backend_available", ["reports-current"]),
        "job-worker": ("eligible", "ready_backend_available", ["reports-current"]),
    },
    "local_ready_backend": {
        "service-worker": ("eligible", "ready_backend_available", ["reports-current"]),
        "job-worker": ("blocked", "no_local_ready_backend", []),
    },
    "local_backend_placement_unknown": {
        "service-worker": ("hold", "backend_locality_unverified", None),
        "job-worker": ("hold", "backend_locality_unverified", None),
    },
}


def client_eligibility(policy, worker, ready):
    if policy == "Cluster":
        backends = sorted({endpoint["id"] for endpoint in ready})
        if backends:
            return "eligible", "ready_backend_available", backends
        return "blocked", "no_ready_backend", []

    local = sorted({endpoint["id"] for endpoint in ready if endpoint.get("nodeName") == worker})
    if local:
        return "eligible", "ready_backend_available", local
    if any(not endpoint.get("nodeName") for endpoint in ready):
        return "hold", "backend_locality_unverified", None
    return "blocked", "no_local_ready_backend", []


def preview(plan, snapshot, now):
    workers = plan["client_workers"]
    if (
        snapshot["observer"] != plan["observer"]
        or snapshot["service_uid"] != plan["service_uid"]
        or snapshot["observed_at"] < plan["cutover_at"]
        or not 0 <= now - snapshot["observed_at"] <= plan["max_age_seconds"]
        or snapshot["complete"] is not True
    ):
        return {worker: ("hold", "service_snapshot_unverified", None) for worker in workers}

    policy = snapshot["internalTrafficPolicy"]
    endpoints = snapshot["endpoints"]
    if policy not in ("Cluster", "Local") or any(
        endpoint.get("terminating") is not False or type(endpoint.get("ready")) is not bool
        for endpoint in endpoints
    ):
        return {worker: ("hold", "traffic_policy_evidence_outside_scope", None) for worker in workers}

    ready = [endpoint for endpoint in endpoints if endpoint["ready"]]
    return {worker: client_eligibility(policy, worker, ready) for worker in workers}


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
                "clients": {
                    worker: {"decision": decision, "reason": reason, "eligible_backend_ids": backends}
                    for worker, (decision, reason, backends) in clients.items()
                },
            }
            for name, clients in outcomes.items()
        ],
        "fixture_sha256": fixture_sha,
        "fixture_hash_unchanged": unchanged,
        "traffic_probes_performed": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
