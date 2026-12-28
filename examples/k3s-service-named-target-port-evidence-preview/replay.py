"""Compare fictional TCP targetPort declarations with published slice ports."""

import hashlib
import json
from pathlib import Path

SEED = Path(__file__).with_name("seed.json")
SERVICE_LABEL = "kubernetes.io/service-name"
EXPECTED = {
    "per_pod_ports_match": ("pass", {
        "service-worker": ("pass", "backend_port_matches", 8080, 8080),
        "job-worker": ("pass", "backend_port_matches", 8081, 8081),
    }),
    "published_port_differs": ("blocked", {
        "service-worker": ("pass", "backend_port_matches", 8080, 8080),
        "job-worker": ("blocked", "backend_port_mismatch", 8081, 8080),
    }),
    "pod_port_capture_missing": ("hold", {
        "service-worker": ("pass", "backend_port_matches", 8080, 8080),
        "job-worker": ("hold", "pod_port_declaration_unverified", None, 8081),
    }),
}


def matching_port(records, name, protocol, number_field):
    numbers = [
        record.get(number_field) for record in records
        if record.get("name") == name and record.get("protocol", "TCP") == protocol
    ]
    if len(numbers) == 1 and type(numbers[0]) is int and 1 <= numbers[0] <= 65535:
        return numbers[0]
    return None


def review_worker(worker, service, slices, pods):
    candidates = [
        (item, endpoint)
        for item in slices
        for endpoint in item["endpoints"]
        if endpoint.get("nodeName") == worker
    ]
    if len(candidates) != 1:
        return "hold", "endpoint_evidence_missing_or_ambiguous", None, None
    item, endpoint = candidates[0]
    if item["service_owner_uid"] != service["uid"]:
        return "hold", "endpoint_slice_owner_unverified", None, None
    if endpoint.get("ready") is not True or endpoint.get("terminating") is not False:
        return "hold", "endpoint_readiness_unverified", None, None

    port = service["port"]
    published = matching_port(item["ports"], port["name"], port["protocol"], "port")
    if published is None:
        return "hold", "published_port_unverified", None, None

    target = endpoint["targetRef"]
    evidence = [
        pod for pod in pods
        if (pod["namespace"], pod["uid"], pod["nodeName"]) == (service["namespace"], target["uid"], worker)
    ]
    if target["kind"] != "Pod" or target["namespace"] != service["namespace"] or len(evidence) != 1:
        return "hold", "pod_identity_unverified", None, published

    declared = matching_port(evidence[0].get("containerPorts", ()), port["targetPort"], port["protocol"], "containerPort")
    if declared is None:
        return "hold", "pod_port_declaration_unverified", None, published
    if declared != published:
        return "blocked", "backend_port_mismatch", declared, published
    return "pass", "backend_port_matches", declared, published


def preview(plan, service, snapshot, now):
    workers = plan["workers"]
    if (
        snapshot["observer"] != plan["observer"]
        or snapshot["observed_at"] < plan["rollout_at"]
        or not 0 <= now - snapshot["observed_at"] <= plan["max_age_seconds"]
        or snapshot["complete"] is not True
    ):
        return "hold", {worker: ("hold", "slice_capture_unverified", None, None) for worker in workers}

    slices = [
        item for item in snapshot["slices"]
        if item["namespace"] == service["namespace"] and item["labels"].get(SERVICE_LABEL) == service["name"]
    ]
    results = {worker: review_worker(worker, service, slices, snapshot["pods"]) for worker in workers}
    decisions = {result[0] for result in results.values()}
    if "blocked" in decisions:
        return "blocked", results
    if "hold" in decisions:
        return "hold", results
    return "pass", results


def main():
    original = SEED.read_bytes()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], seed["service"], case["snapshot"], seed["now"])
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
                "decision": decision,
                "workers": {
                    worker: {"decision": status, "reason": reason, "declared_port": declared, "published_port": published}
                    for worker, (status, reason, declared, published) in workers.items()
                },
            }
            for name, (decision, workers) in outcomes.items()
        ],
        "fixture_sha256": fixture_sha,
        "fixture_hash_unchanged": unchanged,
        "traffic_probes_performed": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
