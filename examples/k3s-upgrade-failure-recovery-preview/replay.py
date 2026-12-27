#!/usr/bin/env python3
"""Review fictional workload recovery after a K3s worker upgrade."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


FIXTURE = Path(__file__).with_name("seed.json")
CASE_IDS = ("probe_passed", "failed_probe_matching_receipt", "failed_probe_wrong_checkpoint")


def fresh(observation, seed):
    observed_at = observation.get("observed_at")
    return (
        type(observed_at) is int
        and seed["upgraded_at"] < observed_at <= seed["evaluated_at"]
        and seed["evaluated_at"] - observed_at <= seed["max_evidence_age_seconds"]
    )


def receipt_mismatches(seed, receipt):
    checkpoint = seed["checkpoint"]
    expected = {
        "worker": seed["upgraded_worker"],
        "workload": seed["workload"],
        "checkpoint": checkpoint["id"],
        "sha256": sha256(checkpoint["content"].encode("utf-8")).hexdigest(),
    }
    return sorted(field for field, value in expected.items() if receipt.get(field) != value)


def assess(seed, case):
    upgraded_worker = seed["upgraded_worker"]
    next_worker = seed["next_worker"]
    probe = case["probe"]
    observations = seed["node_observations"]
    expected_versions = {
        seed["controller"]: seed["target_version"],
        upgraded_worker: seed["target_version"],
        next_worker: seed["prior_version"],
    }
    pending = [
        node for node, version in expected_versions.items()
        if not fresh(observations.get(node, {}), seed)
        or observations[node].get("version") != version
        or observations[node].get("ready") is not True
    ]
    recovery = "not_evaluated"
    mismatches = []
    if pending:
        rollout, reason = "hold", "node_evidence_unverified"
    elif (not fresh(probe, seed) or probe.get("worker") != upgraded_worker
          or probe.get("workload") != seed["workload"] or type(probe.get("passed")) is not bool):
        rollout, reason = "hold", "workload_probe_unverified"
    elif probe["passed"]:
        rollout, reason = "ready_for_review", "post_upgrade_probe_passed"
        recovery = "not_needed"
    else:
        rollout, reason = "hold", "post_upgrade_probe_failed"
        mismatches = receipt_mismatches(seed, case.get("recovery_receipt", {}))
        recovery = "blocked" if mismatches else "ready_for_review"

    return {
        "rollout": rollout,
        "reason": reason,
        "next_worker_for_review": next_worker if rollout == "ready_for_review" else None,
        "recovery": recovery,
        "receipt_mismatch_fields": mismatches,
        "nodes_pending_evidence": pending,
    }


def replay(seed):
    if len({seed["controller"], seed["upgraded_worker"], seed["next_worker"]}) != 3:
        raise ValueError("Expected one fictional control plane and two distinct workers.")
    upgraded_at, evaluated_at, max_age = (
        seed[name] for name in ("upgraded_at", "evaluated_at", "max_evidence_age_seconds")
    )
    if (any(type(value) is not int for value in (upgraded_at, evaluated_at, max_age))
            or not 0 <= upgraded_at <= evaluated_at or max_age < 0):
        raise ValueError("Expected a fixed clock, an upgrade time, and a freshness limit.")
    if tuple(case["id"] for case in seed["cases"]) != CASE_IDS:
        raise ValueError("Expected the three seeded upgrade recovery cases in order.")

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
        print(f"K3s upgrade failure recovery preview failed: {error}", file=sys.stderr)
        return 1

    print(json.dumps({
        "result": "PASS",
        "mode": "advisory",
        "evaluated_at": seed["evaluated_at"],
        "upgrades_performed": 0,
        "recoveries_performed": 0,
        "cluster_writes": 0,
        "fixture_sha256": digest,
        "fixture_hash_unchanged": True,
        "cases": cases,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
