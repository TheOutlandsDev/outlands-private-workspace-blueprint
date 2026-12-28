"""Review fictional recurrence evidence for a closed K3s incident."""

from hashlib import sha256
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
SCOPE = ("incident", "closed_revision", "recovery", "workload", "controller")
EXPECTED = {
    "confirmed_recurrence": ("reopen_for_review", "writer_regression_confirmed", 356),
    "late_preclosure_alert": ("keep_closed", "alert_predates_closure", 345),
    "worker_evidence_from_former_writer": ("hold", "worker_evidence_unverified", 356),
}


def in_scope(plan, receipt):
    return all(receipt.get(key) == plan[key] for key in SCOPE)


def assess(plan, alert, observation):
    if not in_scope(plan, alert) or alert.get("rule") != plan["expected_rule"]:
        return "hold", "alert_scope_mismatch", None
    event = alert.get("event")
    if not isinstance(event, str) or not event or alert.get("state") != "firing":
        return "hold", "firing_event_unverified", None

    fired_at = alert.get("fired_at")
    delivered_at = alert.get("delivered_at")
    closed_at = plan["closed_at"]
    now = plan["reviewed_at"]
    if (type(fired_at) is not int or type(delivered_at) is not int
            or not fired_at <= delivered_at <= now or not closed_at <= delivered_at):
        return "hold", "alert_time_unverified", None
    if fired_at < closed_at:
        return "keep_closed", "alert_predates_closure", fired_at
    if fired_at == closed_at:
        return "hold", "alert_order_at_closure_unverified", fired_at
    if now - fired_at > plan["evidence_max_age"]:
        return "hold", "recurrence_evidence_stale", fired_at

    if (not isinstance(observation, dict) or not in_scope(plan, observation)
            or observation.get("event") != event or observation.get("writer") != plan["writer"]):
        return "hold", "worker_evidence_unverified", fired_at

    observed_at = observation.get("observed_at")
    checkpoint = observation.get("readback_checkpoint")
    if (type(observed_at) is not int or not fired_at <= observed_at <= now
            or type(checkpoint) is not int or checkpoint < 0):
        return "hold", "worker_evidence_unverified", fired_at
    if checkpoint >= plan["accepted_checkpoint"]:
        return "hold", "worker_regression_unconfirmed", fired_at

    return "reopen_for_review", "writer_regression_confirmed", fired_at


def main():
    original = SEED.read_bytes()
    seed = json.loads(original)
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = assess(
            seed["plan"], seed["alerts"][case["alert"]],
            seed["observations"].get(case["observation"]),
        )
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded reopen outcomes: {outcomes}")
    if SEED.read_bytes() != original:
        raise SystemExit("Fixture bytes changed during replay")

    print(json.dumps({
        "result": "PASS",
        "reviewed_at": seed["plan"]["reviewed_at"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason, "alert_fired_at": tick}
            for name, (decision, reason, tick) in outcomes.items()
        ],
        "fixture_sha256": sha256(original).hexdigest(),
        "fixture_hash_unchanged": True,
        "incident_changes": 0,
        "live_probes": 0,
        "notifications_sent": 0,
        "live_storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
