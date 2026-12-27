#!/usr/bin/env python3
"""Review fictional failover choices after an unplanned K3s worker loss."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


FIXTURE = Path(__file__).with_name("seed.json")
CASE_IDS = ("stale_source_evidence", "replica_safe_stateless", "single_writer_unfenced")
RESOURCES = ("cpu_millicores", "memory_mib")


def age_of(observation, evaluated_at):
    observed_at = observation.get("observed_at")
    if type(observed_at) is int and 0 <= observed_at <= evaluated_at:
        return evaluated_at - observed_at
    return None


def fresh(age, max_age):
    return age is not None and age <= max_age


def has_capacity(available, requests):
    for resource in RESOURCES:
        free = available[resource]
        needed = requests[resource]
        if any(type(value) is not int or value < 0 for value in (free, needed)):
            raise ValueError("Resource quantities must be nonnegative integers.")
    return all(available[resource] >= requests[resource] for resource in RESOURCES)


def restore_matches(workload, target, receipt):
    checkpoint_bytes = workload["checkpoint_text"].encode("utf-8")
    return receipt == {
        "workload": workload["id"],
        "target_worker": target,
        "checkpoint_id": workload["checkpoint_id"],
        "sha256": sha256(checkpoint_bytes).hexdigest(),
    }


def assess(seed, case):
    source = seed["source_worker"]
    target = seed["alternate_worker"]
    evaluated_at = seed["evaluated_at"]
    max_age = seed["max_evidence_age_seconds"]
    api = seed["api_probe"]
    observations = case["worker_observations"]
    source_observation = observations.get(source, {})
    target_observation = observations.get(target, {})
    source_age = age_of(source_observation, evaluated_at)
    target_age = age_of(target_observation, evaluated_at)
    workload = seed["workloads"][case["workload"]]
    kind = workload["kind"]
    receipt_matches = restore_matches(workload, target, case.get("restore_receipt")) if kind == "single_writer" else None

    if api.get("available") is not True or not fresh(age_of(api, evaluated_at), max_age):
        decision, reason = "hold", "api_availability_unverified"
    elif not fresh(source_age, max_age):
        decision, reason = "hold", "source_observation_missing_or_stale"
    elif source_observation.get("status") != "unreachable":
        decision, reason = "hold", "source_loss_unverified"
    elif not fresh(target_age, max_age) or target_observation.get("status") != "ready":
        decision, reason = "hold", "alternate_readiness_unverified"
    elif not has_capacity(seed["alternate_available"], workload["requests"]):
        decision, reason = "hold", "alternate_capacity_insufficient"
    elif kind == "stateless" and workload.get("replica_safe") is True:
        decision, reason = "ready_for_review", "replica_safe_stateless_replacement"
    elif kind != "single_writer":
        decision, reason = "blocked", "workload_replica_safety_unverified"
    elif case.get("source_write_isolation_confirmed") is not True:
        decision, reason = "blocked", "source_write_isolation_unverified"
    elif not receipt_matches:
        decision, reason = "blocked", "restore_receipt_missing_or_mismatched"
    else:
        decision, reason = "ready_for_review", "source_fenced_and_restore_verified"

    return {
        "decision": decision,
        "reason": reason,
        "source_observation_age_seconds": source_age,
        "restore_receipt_matches": receipt_matches,
        "proposed_replacement_worker": target if decision == "ready_for_review" else None,
    }


def replay(seed):
    if len({seed["controller"], seed["source_worker"], seed["alternate_worker"]}) != 3:
        raise ValueError("Expected one fictional control plane and two distinct workers.")
    if any(type(seed[field]) is not int or seed[field] < 0
           for field in ("evaluated_at", "max_evidence_age_seconds")):
        raise ValueError("Expected a fixed clock and a nonnegative freshness limit.")
    if tuple(case["id"] for case in seed["cases"]) != CASE_IDS:
        raise ValueError("Expected the three seeded worker-loss cases in order.")

    results = []
    for case in seed["cases"]:
        report = assess(seed, case)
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
        print(f"K3s worker-loss preview failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({
        "result": "PASS",
        "mode": "advisory",
        "evaluated_at": seed["evaluated_at"],
        "failovers_performed": 0,
        "cluster_writes": 0,
        "fixture_sha256": digest,
        "fixture_hash_unchanged": True,
        "cases": cases,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
