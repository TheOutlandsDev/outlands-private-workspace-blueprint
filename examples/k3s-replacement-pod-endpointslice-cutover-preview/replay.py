"""Review fictional EndpointSlice evidence for a replacement Pod cutover."""

import hashlib
import json
from pathlib import Path

SEED = Path(__file__).with_name("seed.json")
SERVICE_LABEL = "kubernetes.io/service-name"
CONTROLLER = "endpointslice-controller.k8s.io"
EXPECTED = {
    "replacement_only_ready": (
        "ready_for_review", "approved_pod_only_ready_backend",
        ["00000000-0000-4000-8000-000000000020"],
    ),
    "wrong_ready_pod_uid": (
        "blocked", "unexpected_ready_backend",
        ["00000000-0000-4000-8000-000000000021"],
    ),
    "incomplete_slice_capture": ("hold", "slice_capture_incomplete", None),
}


def preview(plan, service, snapshot, now):
    if service["publish_not_ready_addresses"] is not False:
        return "hold", "service_readiness_policy_outside_preview_scope", None
    if (
        snapshot["observer"] != plan["observer"]
        or snapshot["observed_at"] < plan["cutover_at"]
        or not 0 <= now - snapshot["observed_at"] <= plan["max_age_seconds"]
    ):
        return "hold", "cutover_snapshot_unverified", None
    if snapshot["complete"] is not True:
        return "hold", "slice_capture_incomplete", None

    ready_backends = set()
    for item in snapshot["slices"]:
        if item["namespace"] != service["namespace"] or item["labels"].get(SERVICE_LABEL) != service["name"]:
            continue
        if item["managed_by"] != CONTROLLER or item["service_owner_uid"] != service["uid"]:
            return "hold", "slice_ownership_unverified", None
        for endpoint in item["endpoints"]:
            conditions = endpoint["conditions"]
            ready = conditions.get("ready")
            serving = conditions.get("serving")
            terminating = conditions.get("terminating")
            if (
                any(type(value) is not bool for value in (ready, serving, terminating))
                or ready != (serving and not terminating)
            ):
                return "hold", "endpoint_conditions_unverified", None
            if ready:
                target = endpoint["targetRef"]
                if target["kind"] != "Pod" or target["namespace"] != service["namespace"] or not target["uid"]:
                    return "hold", "ready_endpoint_target_unverified", None
                ready_backends.add((target["uid"], target["name"], endpoint["nodeName"]))

    expected = (plan["pod_uid"], plan["pod_name"], plan["worker"])
    ready_pod_uids = sorted({uid for uid, _, _ in ready_backends})
    if ready_backends - {expected}:
        return "blocked", "unexpected_ready_backend", ready_pod_uids
    if not ready_backends:
        return "hold", "replacement_endpoint_not_ready", ready_pod_uids
    return "ready_for_review", "approved_pod_only_ready_backend", ready_pod_uids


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
            {"case": name, "decision": decision, "reason": reason, "ready_pod_uids": ready_pod_uids}
            for name, (decision, reason, ready_pod_uids) in outcomes.items()
        ],
        "fixture_sha256": fixture_sha,
        "fixture_hash_unchanged": unchanged,
        "traffic_probes_performed": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
