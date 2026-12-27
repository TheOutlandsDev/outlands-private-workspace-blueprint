#!/usr/bin/env python3
"""Preview whether the next fictional K3s worker is ready for upgrade review."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


FIXTURE = Path(__file__).with_name("seed.json")
CASE_IDS = (
    "prior_nodes_verified",
    "prior_worker_evidence_stale",
    "controller_still_on_old_version",
)


def observation_age(observation, evaluated_at):
    observed_at = observation.get("observed_at")
    if type(observed_at) is int and 0 <= observed_at <= evaluated_at:
        return evaluated_at - observed_at
    return None


def assess(seed, case):
    candidate = case["candidate_worker"]
    preceding_workers = seed["worker_order"][:seed["worker_order"].index(candidate)]
    prerequisites = [seed["controller"], *preceding_workers]
    verified = []
    for node in prerequisites:
        observation = case["node_observations"].get(node, {})
        age = observation_age(observation, seed["evaluated_at"])
        version = observation.get("version")
        if (age is None or age > seed["max_evidence_age_seconds"]
                or not isinstance(version, str) or not version
                or type(observation.get("ready")) is not bool):
            decision, reason = "hold", "prerequisite_evidence_missing_or_stale"
        elif version != seed["target_version"]:
            decision, reason = "blocked", "prerequisite_version_mismatch"
        elif not observation["ready"]:
            decision, reason = "hold", "prerequisite_not_ready"
        else:
            verified.append(node)
            continue
        return {
            "decision": decision,
            "reason": reason,
            "candidate_worker": candidate,
            "verified_prerequisites": verified,
            "blocking_evidence": {"node": node, "version": version, "age_seconds": age},
        }

    return {
        "decision": "ready_for_review",
        "reason": "prior_nodes_verified_at_target_version",
        "candidate_worker": candidate,
        "verified_prerequisites": verified,
        "blocking_evidence": None,
    }


def replay(seed):
    workers = seed["worker_order"]
    if len(workers) != 2 or len({seed["controller"], *workers}) != 3:
        raise ValueError("Expected one fictional control plane and two distinct workers.")
    if any(type(seed[field]) is not int or seed[field] < 0
           for field in ("evaluated_at", "max_evidence_age_seconds")):
        raise ValueError("Expected a fixed clock and a nonnegative freshness limit.")
    if not isinstance(seed["target_version"], str) or not seed["target_version"]:
        raise ValueError("Expected a target version.")
    if tuple(case["id"] for case in seed["cases"]) != CASE_IDS:
        raise ValueError("Expected the three seeded upgrade cases in order.")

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
        print(f"K3s rolling upgrade readiness preview failed: {error}", file=sys.stderr)
        return 1

    print(json.dumps({
        "result": "PASS",
        "mode": "advisory",
        "target_version": seed["target_version"],
        "evaluated_at": seed["evaluated_at"],
        "upgrades_performed": 0,
        "cluster_writes": 0,
        "fixture_sha256": digest,
        "fixture_hash_unchanged": True,
        "cases": cases,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
