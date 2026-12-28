"""Compare fictional client DNS observations with a Service ClusterIP."""

import hashlib
import json
from pathlib import Path

SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "both_workers_match": {
        "service-worker": ("pass", "answer_matches_cluster_ip", ["192.0.2.42"]),
        "job-worker": ("pass", "answer_matches_cluster_ip", ["192.0.2.42"]),
    },
    "one_worker_address_mismatch": {
        "service-worker": ("pass", "answer_matches_cluster_ip", ["192.0.2.42"]),
        "job-worker": ("blocked", "answer_differs_from_cluster_ip", ["192.0.2.17"]),
    },
    "one_worker_observation_stale": {
        "service-worker": ("pass", "answer_matches_cluster_ip", ["192.0.2.42"]),
        "job-worker": ("hold", "dns_observation_outside_address_window", None),
    },
}


def in_address_window(observed_at, effective_at, now, max_age):
    return observed_at >= effective_at and 0 <= now - observed_at <= max_age


def review_client(worker, plan, service, observations, now):
    candidates = [observation for observation in observations if observation["worker"] == worker]
    if len(candidates) != 1:
        return "hold", "dns_observation_missing_or_ambiguous", None

    observation = candidates[0]
    if not in_address_window(observation["observed_at"], service["effective_at"], now, plan["max_age_seconds"]):
        return "hold", "dns_observation_outside_address_window", None
    if (
        observation["qname"].removesuffix(".").lower() != service["fqdn"].removesuffix(".").lower()
        or observation["qtype"] != "A"
        or observation["rcode"] != "NOERROR"
        or observation["complete"] is not True
    ):
        return "hold", "dns_answer_unverified", None

    addresses = sorted(set(observation["addresses"]))
    if addresses != [service["cluster_ip"]]:
        return "blocked", "answer_differs_from_cluster_ip", addresses
    return "pass", "answer_matches_cluster_ip", addresses


def preview(plan, service, observations, now):
    workers = plan["client_workers"]
    if service["observer"] != plan["observer"] or not in_address_window(
        service["observed_at"], service["effective_at"], now, plan["max_age_seconds"]
    ):
        return {worker: ("hold", "service_snapshot_unverified", None) for worker in workers}
    return {worker: review_client(worker, plan, service, observations, now) for worker in workers}


def main():
    original = SEED.read_bytes()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], seed["service"], case["observations"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    fixture_sha = hashlib.sha256(original).hexdigest()
    unchanged = hashlib.sha256(SEED.read_bytes()).hexdigest() == fixture_sha
    if not unchanged:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "cases": [
            {
                "case": name,
                "clients": {
                    worker: {"decision": decision, "reason": reason, "addresses": addresses}
                    for worker, (decision, reason, addresses) in clients.items()
                },
            }
            for name, clients in outcomes.items()
        ],
        "fixture_sha256": fixture_sha,
        "fixture_hash_unchanged": unchanged,
        "live_dns_queries": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
