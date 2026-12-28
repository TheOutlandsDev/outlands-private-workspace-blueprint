"""Compare fictional Service and direct backend connection evidence."""

import hashlib
import json
from pathlib import Path

SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "both_paths_respond": (
        "pass", ("responded", "current_backend_responded"), ("responded", "current_backend_responded")
    ),
    "service_fails_direct_responds": (
        "investigate_service_path",
        ("connection_failed", "connection_failure_recorded"),
        ("responded", "current_backend_responded"),
    ),
    "direct_evidence_stale": (
        "hold", ("responded", "current_backend_responded"), ("hold", "observation_time_unverified")
    ),
}


def review_observation(observation, target, context, now):
    if (
        observation["observer"] != context["observer"]
        or observation["client"] != context["client"]
    ):
        return "hold", "observer_or_client_unverified"
    if observation["target"] != target:
        return "hold", "target_identity_unverified"

    observed_at = observation["observed_at"]
    if (
        observed_at < context["effective_at"]
        or not 0 <= now - observed_at <= context["max_age_seconds"]
    ):
        return "hold", "observation_time_unverified"

    if observation["outcome"] == "responded":
        if observation["responder_uid"] == context["backend"]["target"]["uid"]:
            return "responded", "current_backend_responded"
        return "hold", "backend_response_identity_unverified"
    if observation["outcome"] == "connection_failed" and observation["responder_uid"] is None:
        return "connection_failed", "connection_failure_recorded"
    return "hold", "observation_outcome_unverified"


def preview(context, observations, now):
    backend = context["backend"]
    if (
        backend["ready"] is not True
        or backend["service_uid"] != context["service"]["uid"]
        or backend["worker"] == context["client"]["worker"]
    ):
        unverified = ("hold", "cross_node_backend_unverified")
        return "hold", unverified, unverified

    service = review_observation(observations["service"], context["service"], context, now)
    direct = review_observation(observations["direct"], backend["target"], context, now)
    outcomes = (service[0], direct[0])
    if outcomes == ("responded", "responded"):
        return "pass", service, direct
    if outcomes == ("connection_failed", "responded"):
        return "investigate_service_path", service, direct
    return "hold", service, direct


def main():
    original = SEED.read_bytes()
    seed = json.loads(original)
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["context"], case["observations"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    fixture_sha = hashlib.sha256(original).hexdigest()
    if hashlib.sha256(SEED.read_bytes()).hexdigest() != fixture_sha:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "cases": [
            {
                "case": name,
                "decision": decision,
                "service": {"outcome": service[0], "reason": service[1]},
                "direct": {"outcome": direct[0], "reason": direct[1]},
            }
            for name, (decision, service, direct) in outcomes.items()
        ],
        "fixture_sha256": fixture_sha,
        "fixture_hash_unchanged": True,
        "traffic_probes_performed": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
