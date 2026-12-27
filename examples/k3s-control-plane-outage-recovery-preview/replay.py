#!/usr/bin/env python3
"""Review fictional worker evidence after a K3s control-plane outage."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


FIXTURE = Path(__file__).with_name("seed.json")
CASE_IDS = ("api_unavailable", "api_recovered_partial_evidence", "api_recovered_fresh_evidence")


def fresh(observed_at, evaluated_at, max_age):
    return type(observed_at) is int and 0 <= evaluated_at - observed_at <= max_age


def classify_worker(observation, recovered_at, evaluated_at, max_age):
    observed_at = observation.get("observed_at")
    if type(observed_at) is not int or type(observation.get("ready")) is not bool:
        return "missing"
    if observed_at <= recovered_at:
        return "from_before_recovery"
    if not fresh(observed_at, evaluated_at, max_age):
        return "stale_or_future"
    return "ready" if observation["ready"] else "not_ready"


def assess(case, workers, evaluated_at, max_age):
    api = case["api_probe"]
    api_observed_at = api.get("observed_at")
    recovered_at = case.get("api_recovered_at")
    if api.get("available") is not True or not fresh(api_observed_at, evaluated_at, max_age):
        decision, reason = "hold", "api_unavailable_or_unverified"
        evidence = dict.fromkeys(workers, "deferred")
    elif type(recovered_at) is not int or not 0 <= recovered_at <= api_observed_at:
        decision, reason = "hold", "api_recovery_time_unverified"
        evidence = dict.fromkeys(workers, "deferred")
    else:
        observations = case["ready_by_worker"]
        evidence = {
            worker: classify_worker(observations.get(worker, {}), recovered_at, evaluated_at, max_age)
            for worker in workers
        }
        if all(status == "ready" for status in evidence.values()):
            decision, reason = "ready_for_review", "all_workers_ready_after_api_recovery"
        else:
            decision, reason = "hold", "worker_evidence_incomplete_after_api_recovery"

    return {
        "decision": decision,
        "reason": reason,
        "workers_pending": [worker for worker, status in evidence.items() if status != "ready"],
        "worker_evidence": evidence,
    }


def replay(seed):
    workers = seed["workers"]
    evaluated_at = seed["evaluated_at"]
    max_age = seed["max_evidence_age_seconds"]
    if len(workers) != 2 or len({seed["controller"], *workers}) != 3:
        raise ValueError("Expected one fictional control plane and two distinct workers.")
    if any(type(value) is not int or value < 0 for value in (evaluated_at, max_age)):
        raise ValueError("Expected a fixed clock and a nonnegative freshness limit.")
    if tuple(case["id"] for case in seed["cases"]) != CASE_IDS:
        raise ValueError("Expected the three seeded API recovery cases in order.")

    results = []
    for case in seed["cases"]:
        report = assess(case, workers, evaluated_at, max_age)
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
        print(f"K3s control-plane recovery preview failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({
        "result": "PASS",
        "mode": "advisory",
        "evaluated_at": seed["evaluated_at"],
        "cluster_writes": 0,
        "fixture_sha256": digest,
        "fixture_hash_unchanged": True,
        "cases": cases,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
