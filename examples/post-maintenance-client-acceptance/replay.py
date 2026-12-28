"""Evaluate fictional client acceptance evidence after maintenance."""

import json
from pathlib import Path
import re

FRESHNESS_LIMIT = 30
SEED = Path(__file__).with_name("seed.json")


def fixture_id(value, kind):
    return isinstance(value, str) and re.fullmatch(
        rf"fixture-{kind}-[a-z0-9]+(?:-[a-z0-9]+)*", value
    ) is not None


def valid_tick(value):
    return type(value) is int and value >= 0


def evidence_problem(evidence, maintenance, success_status):
    if not isinstance(evidence, dict) or (
        not fixture_id(evidence.get("run_id"), "run")
        or not fixture_id(evidence.get("client_id"), "client")
        or not valid_tick(evidence.get("observed_at"))
        or evidence.get("outcome") not in (success_status, "failed")
    ):
        return "malformed"
    if evidence["run_id"] != maintenance["run_id"]:
        return "wrong_run"
    observation_time = evidence["observed_at"]
    age = maintenance["evaluated_at"] - observation_time
    if observation_time < maintenance["finished_at"] or not 0 <= age <= FRESHNESS_LIMIT:
        return "outside_window"
    if evidence["outcome"] == "failed":
        return "failed"
    return None


def evaluate(maintenance, join, reconnect):
    """Return a decision and reason for one synthetic maintenance run."""
    if not isinstance(maintenance, dict) or (
        not fixture_id(maintenance.get("run_id"), "run")
        or not fixture_id(maintenance.get("expected_checkpoint"), "checkpoint")
        or not valid_tick(maintenance.get("finished_at"))
        or not valid_tick(maintenance.get("evaluated_at"))
        or maintenance["evaluated_at"] < maintenance["finished_at"]
        or type(maintenance.get("service_healthy")) is not bool
    ):
        return "HOLD", "maintenance_malformed"
    if not maintenance["service_healthy"]:
        return "HOLD", "service_unhealthy"

    if join is None:
        return "PENDING", "join_missing"
    problem = evidence_problem(join, maintenance, "joined")
    if problem:
        return "HOLD", f"join_{problem}"

    if reconnect is None:
        return "PENDING", "reconnect_missing"
    problem = evidence_problem(reconnect, maintenance, "reconnected")
    if problem:
        return "HOLD", f"reconnect_{problem}"
    if reconnect["client_id"] != join["client_id"]:
        return "HOLD", "reconnect_client_mismatch"
    if reconnect["observed_at"] <= join["observed_at"]:
        return "HOLD", "reconnect_not_after_join"

    checkpoint = reconnect.get("checkpoint")
    if not fixture_id(checkpoint, "checkpoint"):
        return "HOLD", "reconnect_checkpoint_malformed"
    if checkpoint != maintenance["expected_checkpoint"]:
        return "HOLD", "reconnect_checkpoint_mismatch"
    return "ACCEPTED", "client_checkpoint_verified"


def replay(fixture):
    if not isinstance(fixture, dict) or fixture.get("fictional") is not True:
        raise ValueError("expected a fictional fixture")
    cases = fixture["cases"]
    if not isinstance(cases, list) or not cases:
        raise ValueError("expected fixture cases")

    results = []
    case_ids = set()
    for case in cases:
        case_id = case["id"]
        if not fixture_id(case_id, "case") or case_id in case_ids:
            raise ValueError("expected a unique fictional case ID")
        case_ids.add(case_id)
        decision, reason = evaluate(case["maintenance"], case["join"], case["reconnect"])
        observed = {"decision": decision, "reason": reason}
        results.append({
            "case": case_id,
            **observed,
            "matches_expected": observed == case["expected"],
        })

    return {
        "fictional_fixture": True,
        "live_checks_performed": False,
        "result": "PASS" if all(row["matches_expected"] for row in results) else "FAIL",
        "cases": results,
    }


def main():
    try:
        result = replay(json.loads(SEED.read_text(encoding="utf-8")))
    except (OSError, KeyError, TypeError, ValueError):
        print(json.dumps({"result": "FAIL", "error": "invalid fictional fixture"}))
        return 1
    print(json.dumps(result, indent=2))
    return 0 if result["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
