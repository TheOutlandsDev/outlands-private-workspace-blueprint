"""Join fictional DNS, TLS, and HTTP evidence for one HTTPS attempt per client."""

import hashlib
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "both_clients_reach_current_workload": (
        "pass", {"west-client": ("pass", "current_workload"), "east-client": ("pass", "current_workload")}
    ),
    "one_client_gets_previous_workload": (
        "blocked", {"west-client": ("pass", "current_workload"), "east-client": ("blocked", "unexpected_workload")}
    ),
    "one_client_http_belongs_to_prior_session": (
        "hold", {"west-client": ("pass", "current_workload"), "east-client": ("hold", "session_unverified")}
    ),
}


def nonempty_text(value):
    return isinstance(value, str) and bool(value)


def review_client(plan, client, chain, now):
    if not isinstance(chain, dict):
        return "hold", "evidence_missing"
    records = [chain.get(stage) for stage in ("dns", "tls", "http")]
    if any(not isinstance(record, dict) for record in records):
        return "hold", "evidence_missing"
    dns, tls, http = records
    session = dns.get("session")
    if not nonempty_text(session) or any(
        (record.get("client"), record.get("session"), record.get("hostname"), record.get("cutover"))
        != (client, session, plan["hostname"], plan["cutover"])
        for record in records
    ):
        return "hold", "session_unverified"

    times = [record.get("observed_at") for record in records]
    if any(
        type(time) is not int or time < plan["cutover_at"] or not 0 <= now - time <= plan["max_age_seconds"]
        for time in times
    ) or times != sorted(times):
        return "hold", "observations_outside_review_window"

    answer = dns.get("answer")
    if not nonempty_text(answer) or tls.get("peer") != answer or http.get("peer") != answer:
        return "hold", "destination_unverified"
    if http.get("path") != plan["path"]:
        return "hold", "request_path_unverified"
    if answer != plan["clients"][client]:
        return "blocked", "unexpected_ingress"

    revision = tls.get("certificate_revision")
    if not nonempty_text(revision):
        return "hold", "certificate_revision_unverified"
    if revision != plan["certificate_revision"]:
        return "blocked", "unexpected_certificate_revision"

    status = http.get("status")
    if type(status) is not int or not 100 <= status <= 599:
        return "hold", "http_status_unverified"
    if status != 200:
        return "blocked", "unexpected_http_status"

    workload = http.get("workload")
    if not nonempty_text(workload):
        return "hold", "workload_unverified"
    if workload != plan["workload"]:
        return "blocked", "unexpected_workload"
    return "pass", "current_workload"


def preview(plan, evidence, now):
    results = {client: review_client(plan, client, evidence.get(client), now) for client in plan["clients"]}
    decisions = {decision for decision, _ in results.values()}
    if "blocked" in decisions:
        return "blocked", results
    if decisions == {"pass"}:
        return "pass", results
    return "hold", results


def main():
    original = SEED.read_bytes()
    fixture_hash = hashlib.sha256(original).hexdigest()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], case["evidence"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    if hashlib.sha256(SEED.read_bytes()).hexdigest() != fixture_hash:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "cases": [
            {
                "case": name,
                "decision": decision,
                "clients": {
                    client: {"decision": client_decision, "reason": reason}
                    for client, (client_decision, reason) in clients.items()
                },
            }
            for name, (decision, clients) in outcomes.items()
        ],
        "fixture_sha256": fixture_hash,
        "fixture_hash_unchanged": True,
        "dns_queries": 0,
        "tls_connections": 0,
        "http_requests": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
