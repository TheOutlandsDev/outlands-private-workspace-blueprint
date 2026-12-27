#!/usr/bin/env python3
"""Review fictional fleet and endpoint evidence after the last K3s worker upgrade."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


FIXTURE = Path(__file__).with_name("seed.json")
CASE_IDS = ("fleet_verified", "worker_still_cordoned", "previous_rollout_backend_ready")
BACKEND_FIELDS = ("id", "worker", "revision")


def fresh_after_upgrade(observed_at, seed):
    return (
        type(observed_at) is int
        and seed["upgrade_completed_at"] < observed_at <= seed["evaluated_at"]
        and seed["evaluated_at"] - observed_at <= seed["max_evidence_age_seconds"]
    )


def backend_identity(backend):
    return tuple(backend[field] for field in BACKEND_FIELDS)


def describe_backends(identities):
    return [dict(zip(BACKEND_FIELDS, identity)) for identity in sorted(identities)]


def assess(seed, case, expected_backends):
    observations = case["node_observations"]
    pending_nodes = []
    for node in (seed["controller"], *seed["workers"]):
        evidence = observations.get(node, {})
        if (not fresh_after_upgrade(evidence.get("observed_at"), seed)
                or evidence.get("version") != seed["target_version"]
                or evidence.get("ready") is not True):
            pending_nodes.append(node)

    pending_scheduling = [
        worker for worker in seed["workers"]
        if observations.get(worker, {}).get("schedulable") is not True
    ]
    snapshot = case["endpoint_snapshot"]
    missing = unexpected = None
    if pending_nodes:
        decision, reason = "hold", "node_evidence_unverified"
    elif pending_scheduling:
        decision, reason = "hold", "worker_scheduling_unverified"
    elif (snapshot.get("service") != seed["service"]
          or not fresh_after_upgrade(snapshot.get("observed_at"), seed)):
        decision, reason = "hold", "endpoint_evidence_unverified"
    else:
        ready_backends = {
            backend_identity(backend) for backend in snapshot["backends"]
            if backend.get("ready") is True
        }
        missing = describe_backends(expected_backends - ready_backends)
        unexpected = describe_backends(ready_backends - expected_backends)
        if missing or unexpected:
            decision, reason = "blocked", "ready_backend_set_mismatch"
        else:
            decision, reason = "ready_for_review", "fleet_and_ready_backends_verified"

    return {
        "decision": decision,
        "reason": reason,
        "nodes_pending_evidence": pending_nodes,
        "workers_pending_scheduling": pending_scheduling,
        "missing_ready_backends": missing,
        "unexpected_ready_backends": unexpected,
    }


def replay(seed):
    workers = seed["workers"]
    if len(workers) != 2 or len({seed["controller"], *workers}) != 3:
        raise ValueError("Expected one fictional control plane and two distinct workers.")
    completed_at, evaluated_at, max_age = (
        seed[name] for name in ("upgrade_completed_at", "evaluated_at", "max_evidence_age_seconds")
    )
    if (any(type(value) is not int for value in (completed_at, evaluated_at, max_age))
            or not 0 <= completed_at <= evaluated_at or max_age < 0):
        raise ValueError("Expected a fixed clock, an upgrade completion time, and a freshness limit.")
    expected = {backend_identity(backend) for backend in seed["expected_ready_backends"]}
    if len(expected) != 2 or {worker for _, worker, _ in expected} != set(workers):
        raise ValueError("Expected one seeded service backend per worker.")
    if tuple(case["id"] for case in seed["cases"]) != CASE_IDS:
        raise ValueError("Expected the three seeded fleet acceptance cases in order.")

    results = []
    for case in seed["cases"]:
        report = assess(seed, case, expected)
        if report != case["expected"]:
            raise ValueError(f"Unexpected result for {case['id']}.")
        results.append({"id": case["id"], **report})
    return results


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        original = FIXTURE.read_bytes()
        digest = sha256(original).hexdigest()
        seed = json.loads(original)
        cases = replay(seed)
        if sha256(FIXTURE.read_bytes()).hexdigest() != digest:
            raise ValueError("The fixture SHA-256 changed during replay.")
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"K3s post-upgrade fleet acceptance preview failed: {error}", file=sys.stderr)
        return 1

    print(json.dumps({
        "result": "PASS",
        "mode": "advisory",
        "evaluated_at": seed["evaluated_at"],
        "upgrades_performed": 0,
        "uncordons_performed": 0,
        "cluster_writes": 0,
        "fixture_sha256": digest,
        "fixture_hash_unchanged": True,
        "cases": cases,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
