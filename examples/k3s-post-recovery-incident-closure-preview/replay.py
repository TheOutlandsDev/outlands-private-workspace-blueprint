"""Evaluate fictional incident-closure evidence without applying the closure."""

from hashlib import sha256
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
SCOPE = ("incident", "recovery", "workload", "controller")
EXPECTED = {
    "current_closure_review": ("pass", "ready_for_closure_review", None),
    "approval_for_prior_revision": ("hold", "approval_revision_mismatch", None),
    "recovery_alert_still_firing": ("blocked", "recovery_alert_firing", "fixture-writer-alert"),
}


def in_scope(plan, receipt):
    return all(receipt.get(key) == plan[key] for key in SCOPE)


def assess(plan, stability, alerts, approval):
    if not in_scope(plan, stability) or not in_scope(plan, alerts):
        return "hold", "recovery_evidence_scope_mismatch", None
    if (stability.get("decision") != "pass" or stability.get("writer") != plan["writer"]
            or stability.get("former_writer") != plan["former_writer"]):
        return "hold", "stability_unverified", None

    now = plan["reviewed_at"]
    stability_tick = stability.get("window_ended_at")
    alert_tick = alerts.get("observed_at")
    if (type(stability_tick) is not int or type(alert_tick) is not int
            or not plan["handoff_at"] <= stability_tick <= alert_tick <= now
            or not 0 <= now - alert_tick <= plan["alert_max_age"]):
        return "hold", "alert_snapshot_time_unverified", None

    states = alerts.get("states")
    if not isinstance(states, dict):
        return "hold", "alert_resolution_unverified", None
    for alert in plan["required_alerts"]:
        if states.get(alert) == "firing":
            return "blocked", "recovery_alert_firing", alert
    if alerts.get("complete") is not True or any(
        states.get(alert) != "resolved" for alert in plan["required_alerts"]
    ):
        return "hold", "alert_resolution_unverified", None

    if not in_scope(plan, approval):
        return "hold", "approval_scope_mismatch", None
    revision = approval.get("incident_revision")
    if type(revision) is not int or revision != plan["incident_revision"]:
        return "hold", "approval_revision_mismatch", None
    if (approval.get("decision") != "approve" or approval.get("action") != "review_incident_closure"
            or approval.get("reviewer") != plan["reviewer"]):
        return "hold", "closure_approval_unverified", None
    stability_receipt = stability.get("receipt")
    alert_snapshot = alerts.get("snapshot")
    if (not isinstance(stability_receipt, str) or not stability_receipt
            or not isinstance(alert_snapshot, str) or not alert_snapshot
            or approval.get("stability_receipt") != stability_receipt
            or approval.get("alert_snapshot") != alert_snapshot):
        return "hold", "approval_evidence_mismatch", None

    approved_at = approval.get("approved_at")
    expires_at = approval.get("expires_at")
    if (type(approved_at) is not int or type(expires_at) is not int
            or not alert_tick <= approved_at <= now < expires_at):
        return "hold", "closure_approval_time_unverified", None
    return "pass", "ready_for_closure_review", None


def main():
    original = SEED.read_bytes()
    seed = json.loads(original)
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = assess(
            seed["plan"], seed["stability"], seed["alerts"][case["alerts"]],
            seed["approval"] | case["approval_changes"],
        )

    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded closure outcomes: {outcomes}")
    if SEED.read_bytes() != original:
        raise SystemExit("Fixture bytes changed during replay")

    print(json.dumps({
        "result": "PASS",
        "reviewed_at": seed["plan"]["reviewed_at"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason, "alert": alert}
            for name, (decision, reason, alert) in outcomes.items()
        ],
        "fixture_sha256": sha256(original).hexdigest(),
        "fixture_hash_unchanged": True,
        "incident_closures": 0,
        "incident_changes": 0,
        "notifications_sent": 0,
        "live_storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
