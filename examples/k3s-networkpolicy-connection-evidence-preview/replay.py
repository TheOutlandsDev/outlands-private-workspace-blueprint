"""Review fictional directional NetworkPolicy evidence for a TCP connection."""

import hashlib
import json
from pathlib import Path

SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "both_directions_allow": (
        "pass",
        ("allowed", "matching_allow_rule", ["client-egress"]),
        ("allowed", "matching_allow_rule", ["reports-ingress"]),
    ),
    "destination_ingress_has_no_match": (
        "blocked",
        ("allowed", "matching_allow_rule", ["client-egress"]),
        ("denied", "isolated_without_matching_allow", []),
    ),
    "destination_policy_capture_incomplete": (
        "hold",
        ("allowed", "matching_allow_rule", ["client-egress"]),
        ("hold", "policy_capture_unverified", None),
    ),
}


def matches_labels(selector, labels):
    return all(labels.get(key) == value for key, value in selector.items())


def review_direction(plan, capture, pod, peer, port, now):
    observed_at = capture["observed_at"]
    if (
        capture["observer"] != plan["observer"]
        or capture["namespace"] != pod["namespace"]
        or capture["complete"] is not True
        or observed_at < plan["effective_at"]
        or not 0 <= now - observed_at <= plan["max_age_seconds"]
    ):
        return "hold", "policy_capture_unverified", None

    selected = [
        policy for policy in capture["policies"]
        if matches_labels(policy["pod_selector"], pod["labels"])
    ]
    if not selected:
        return "allowed", "pod_non_isolated", []

    allowing = sorted({
        policy["name"]
        for policy in selected
        if any(
            rule["tcp_port"] == port and matches_labels(rule["peer_selector"], peer["labels"])
            for rule in policy["rules"]
        )
    })
    if allowing:
        return "allowed", "matching_allow_rule", allowing
    return "denied", "isolated_without_matching_allow", []


def preview(plan, connection, captures, now):
    source = connection["source"]
    destination = connection["destination"]
    if source["namespace"] != destination["namespace"]:
        unverified = ("hold", "cross_namespace_evidence_outside_scope", None)
        return "hold", unverified, unverified

    port = connection["tcp_port"]
    egress = review_direction(plan, captures["egress"], source, destination, port, now)
    ingress = review_direction(plan, captures["ingress"], destination, source, port, now)
    statuses = {egress[0], ingress[0]}
    if "denied" in statuses:
        return "blocked", egress, ingress
    if "hold" in statuses:
        return "hold", egress, ingress
    return "pass", egress, ingress


def describe(result):
    decision, reason, policies = result
    return {"decision": decision, "reason": reason, "allowing_policies": policies}


def main():
    original = SEED.read_bytes()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], seed["connection"], case["captures"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    fixture_sha = hashlib.sha256(original).hexdigest()
    unchanged = hashlib.sha256(SEED.read_bytes()).hexdigest() == fixture_sha
    if not unchanged:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "tcp_port": seed["connection"]["tcp_port"],
        "cases": [
            {"case": name, "decision": decision, "egress": describe(egress), "ingress": describe(ingress)}
            for name, (decision, egress, ingress) in outcomes.items()
        ],
        "fixture_sha256": fixture_sha,
        "fixture_hash_unchanged": unchanged,
        "traffic_probes_performed": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
