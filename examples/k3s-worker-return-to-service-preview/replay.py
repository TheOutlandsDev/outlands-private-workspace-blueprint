#!/usr/bin/env python3
"""Preview three fictional K3s worker return-to-service decisions."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


FIXTURE = Path(__file__).with_name("seed.json")
CASE_IDS = ("fresh_target_evidence", "stale_target_evidence", "failed_target_probe")
EXPECTED_FIELDS = ("decision", "reason", "target_ready_age_seconds", "target_probe_age_seconds")


def evidence_age(observation, completed_at, evaluated_at):
    recorded_at = observation.get("observed_at")
    if type(recorded_at) is int and completed_at <= recorded_at <= evaluated_at:
        return evaluated_at - recorded_at
    return None


def assess(target, ready, probe, completed_at, evaluated_at, max_age):
    ready_age = evidence_age(ready, completed_at, evaluated_at)
    probe_age = evidence_age(probe, completed_at, evaluated_at)
    if ready_age is None or ready_age > max_age or type(ready.get("ready")) is not bool:
        decision, reason = "hold", "target_ready_evidence_missing_or_stale"
    elif not ready["ready"]:
        decision, reason = "blocked", "target_not_ready"
    elif probe_age is None or probe_age > max_age or type(probe.get("passed")) is not bool:
        decision, reason = "hold", "target_probe_evidence_missing_or_stale"
    elif not probe["passed"]:
        decision, reason = "blocked", "target_probe_failed"
    else:
        decision, reason = "ready_for_review", "fresh_target_ready_and_probe_passed"

    return {
        "target_worker": target,
        "decision": decision,
        "reason": reason,
        "target_ready_age_seconds": ready_age,
        "target_probe_age_seconds": probe_age,
    }


def replay(seed):
    target = seed["target_worker"]
    peer = seed["peer_worker"]
    roles = seed["nodes"]
    if (len({seed["controller"], target, peer}) != 3
            or roles[seed["controller"]] != "control-plane"
            or roles[target] != "worker" or roles[peer] != "worker"):
        raise ValueError("Expected one fictional control plane and two distinct workers.")
    completed_at = seed["maintenance_completed_at"]
    evaluated_at = seed["evaluated_at"]
    max_age = seed["max_evidence_age_seconds"]
    if (any(type(value) is not int for value in (completed_at, evaluated_at, max_age))
            or not 0 <= completed_at <= evaluated_at or max_age < 0):
        raise ValueError("Expected a fixed clock, a completed maintenance window, and a freshness limit.")
    if tuple(case["id"] for case in seed["cases"]) != CASE_IDS:
        raise ValueError("Expected the three seeded return-to-service cases in order.")

    results = []
    for case in seed["cases"]:
        # Evidence is keyed by worker. Peer observations cannot authorize the target.
        ready = case["controller_ready_by_worker"].get(target, {})
        probe = case["probe_by_worker"].get(target, {})
        report = assess(target, ready, probe, completed_at, evaluated_at, max_age)
        if {field: report[field] for field in EXPECTED_FIELDS} != case["expected"]:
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
        print(f"K3s worker return-to-service preview failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({
        "result": "PASS",
        "mode": "advisory",
        "evaluated_at": seed["evaluated_at"],
        "uncordons_performed": 0,
        "cluster_writes": 0,
        "fixture_sha256": digest,
        "fixture_hash_unchanged": True,
        "cases": cases,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
