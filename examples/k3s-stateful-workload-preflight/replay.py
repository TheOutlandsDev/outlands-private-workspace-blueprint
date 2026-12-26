#!/usr/bin/env python3
"""Check three advisory K3s placements using a fictional frozen snapshot."""

import argparse
import hashlib
import json
from pathlib import Path
import sys


FIXTURE = Path(__file__).with_name("seed.json")
CASE_IDS = ("eligible_placement", "stale_readiness", "storage_mismatch")
DECISION_FIELDS = ("decision", "reason", "detail", "target_ready_age_seconds")


def assess(workload, nodes, volume, evaluated_at, max_ready_age):
    target = workload["target_node"]
    worker = nodes.get(target, {})
    observed_at = worker.get("observed_at_seconds")
    age = evaluated_at - observed_at if type(observed_at) is int and observed_at <= evaluated_at else None
    volume_id = workload["required_volume"]
    volume_node = volume.get("node")

    if worker.get("role") != "worker":
        decision, reason = "blocked", "target_worker_unverified"
        detail = f"Verify that {target} is an intended worker."
    elif age is None or age > max_ready_age:
        decision, reason = "hold", "target_readiness_stale"
        detail = f"Refresh the Ready observation for {target}."
    elif worker.get("ready") is not True:
        decision, reason = "hold", "target_not_ready"
        detail = f"Verify that {target} is Ready."
    elif volume.get("id") != volume_id or volume.get("phase") != "Bound" or not volume_node:
        decision, reason = "blocked", "local_volume_binding_unverified"
        detail = f"Verify the local binding for volume {volume_id}."
    elif volume_node != target:
        decision, reason = "blocked", "local_volume_node_mismatch"
        detail = f"Volume {volume_id} is bound to {volume_node}. The intended worker is {target}."
    else:
        decision, reason = "eligible", "target_ready_and_volume_matches"
        detail = "The intended worker has fresh readiness evidence and a matching bound volume."

    return {
        "workload": workload["id"],
        "target_node": target,
        "required_volume": volume_id,
        "volume_node": volume_node,
        "target_ready_age_seconds": age,
        "decision": decision,
        "reason": reason,
        "detail": detail,
    }


def replay(seed):
    workload = seed["workload"]
    target = workload["target_node"]
    evaluated_at = seed["evaluated_at_seconds"]
    max_ready_age = seed["max_ready_age_seconds"]
    if type(evaluated_at) is not int or type(max_ready_age) is not int or max_ready_age < 0:
        raise ValueError("Expected a fixed integer clock and a nonnegative integer freshness limit.")
    if tuple(case["id"] for case in seed["cases"]) != CASE_IDS:
        raise ValueError("Expected the three seeded placement cases in order.")

    results = []
    for case in seed["cases"]:
        worker = dict(seed["nodes"][target], observed_at_seconds=case["target_observed_at_seconds"])
        nodes = seed["nodes"].copy()
        nodes[target] = worker
        volume = dict(seed["volume"], node=case["volume_node"])
        report = assess(workload, nodes, volume, evaluated_at, max_ready_age)
        if {field: report[field] for field in DECISION_FIELDS} != case["expected"]:
            raise ValueError(f"Unexpected placement decision for {case['id']}.")
        results.append({"id": case["id"], **report})
    return results


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        original = FIXTURE.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        cases = replay(json.loads(original))
        if hashlib.sha256(FIXTURE.read_bytes()).hexdigest() != digest:
            raise ValueError("The fixture SHA-256 changed during replay.")
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"K3s preflight replay failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"result": "PASS", "mode": "advisory", "cluster_writes": 0,
                      "fixture_sha256": digest, "fixture_hash_unchanged": True,
                      "cases": cases}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
