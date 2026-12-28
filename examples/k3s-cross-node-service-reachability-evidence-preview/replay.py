"""Compare recorded fictional Service and direct backend reachability evidence."""

import hashlib
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "both_paths_reach_current_backend": ("pass", "both_paths_reached_current_backend"),
    "service_timeout_direct_backend_responds": ("service_path_failure", "service_timeout_direct_backend_reached"),
    "direct_evidence_is_stale": ("hold", "direct_observation_outside_review_window"),
}


def observation_issue(observation, plan, path, now):
    if not isinstance(observation, dict):
        return "observation_missing"
    recorded_at = observation.get("observed_at")
    if (
        type(recorded_at) is not int
        or recorded_at < plan["effective_at"]
        or not 0 <= now - recorded_at <= plan["max_age_seconds"]
    ):
        return "observation_outside_review_window"
    if (
        observation.get("observer") != plan["observer"]
        or observation.get("client") != plan["client"]
        or observation.get("protocol") != plan["protocol"]
        or observation.get("target") != plan["targets"][path]
    ):
        return "observation_identity_unverified"
    if observation.get("outcome") == "response":
        if observation.get("responder") != plan["current_backend"]:
            return "current_backend_unverified"
    elif observation.get("outcome") != "timeout" or observation.get("responder") is not None:
        return "observation_outcome_unverified"
    return None


def preview(plan, case, now):
    observations = case["observations"]
    for path in ("service", "direct"):
        issue = observation_issue(observations.get(path), plan, path, now)
        if issue:
            return "hold", f"{path}_{issue}"

    service = observations["service"]
    direct = observations["direct"]
    if abs(service["observed_at"] - direct["observed_at"]) > plan["max_pair_skew_seconds"]:
        return "hold", "observations_not_comparable_in_time"
    if direct["outcome"] != "response":
        return "hold", "direct_backend_reachability_unverified"
    if service["outcome"] == "timeout":
        return "service_path_failure", "service_timeout_direct_backend_reached"
    return "pass", "both_paths_reached_current_backend"


def main():
    original = SEED.read_bytes()
    fixture_hash = hashlib.sha256(original).hexdigest()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], case, seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    if hashlib.sha256(SEED.read_bytes()).hexdigest() != fixture_hash:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason}
            for name, (decision, reason) in outcomes.items()
        ],
        "fixture_sha256": fixture_hash,
        "fixture_hash_unchanged": True,
        "live_probes_performed": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
