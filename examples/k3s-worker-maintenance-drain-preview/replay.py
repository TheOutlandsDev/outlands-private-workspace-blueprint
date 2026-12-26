#!/usr/bin/env python3
"""Preview three fictional worker maintenance decisions from a fixed snapshot."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


FIXTURE = Path(__file__).with_name("seed.json")
CASE_IDS = ("ready_for_review", "hold_for_availability", "block_for_local_storage")
RESOURCES = ("cpu_millicores", "memory_mib")
DECISION_FIELDS = ("decision", "reason", "proposed_move")


def resource_values(resources):
    values = tuple(resources[key] for key in RESOURCES)
    if any(type(value) is not int or value < 0 for value in values):
        raise ValueError("Resource quantities must be nonnegative integers.")
    return values


def assess(seed, case):
    worker = seed["maintenance_worker"]
    alternate = seed["alternate_worker"]
    workload = seed["workload"]
    nodes = seed["nodes"]
    candidate = nodes[alternate]
    if worker == alternate or workload["node"] != worker or nodes[worker]["role"] != "worker":
        raise ValueError("The workload must be on the worker being reviewed for maintenance.")

    allowed = case["disruptions_allowed"]
    if type(allowed) is not int or allowed < 0:
        raise ValueError("The declared disruption allowance must be a nonnegative integer.")
    volume = case["local_volume"]
    if volume is not None and volume["bound_node"] != worker:
        raise ValueError("The supplied local volume must be bound to the current worker.")

    requested = resource_values(workload["requests"])
    available = resource_values(candidate["available"])
    fits = all(free >= needed for free, needed in zip(available, requested))
    proposed_move = None
    if volume is not None:
        decision, reason = "blocked", "local_volume_pinned_to_maintenance_worker"
    elif candidate.get("role") != "worker" or candidate.get("ready") is not True:
        decision, reason = "hold", "alternate_worker_not_ready"
    elif not fits:
        decision, reason = "hold", "alternate_capacity_insufficient"
    elif allowed == 0:
        decision, reason = "hold", "no_disruptions_allowed"
    else:
        decision, reason = "ready_for_review", "alternate_capacity_and_disruption_allowance"
        proposed_move = {"from": worker, "to": alternate}

    return {
        "id": case["id"],
        "workload": workload["id"],
        "maintenance_worker": worker,
        "alternate_worker": alternate,
        "disruptions_allowed": allowed,
        "local_volume": volume,
        "alternate_has_capacity": fits,
        "decision": decision,
        "reason": reason,
        "proposed_move": proposed_move,
    }


def replay(seed):
    if tuple(case["id"] for case in seed["cases"]) != CASE_IDS:
        raise ValueError("Expected the three seeded drain-preview cases in order.")
    results = []
    for case in seed["cases"]:
        report = assess(seed, case)
        if {field: report[field] for field in DECISION_FIELDS} != case["expected"]:
            raise ValueError(f"Unexpected drain-preview decision for {case['id']}.")
        results.append(report)
    return results


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        original = FIXTURE.read_bytes()
        digest = sha256(original).hexdigest()
        cases = replay(json.loads(original))
        if sha256(FIXTURE.read_bytes()).hexdigest() != digest:
            raise ValueError("The fixture SHA-256 changed during replay.")
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"K3s drain preview failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"result": "PASS", "mode": "advisory", "evictions_performed": 0,
                      "cluster_writes": 0, "fixture_sha256": digest,
                      "fixture_hash_unchanged": True, "cases": cases}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
