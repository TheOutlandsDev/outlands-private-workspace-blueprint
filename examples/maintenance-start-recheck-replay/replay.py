"""Check fictional approval and final occupancy before a planned restart."""

import json
import re
from pathlib import Path

MAX_RECHECK_AGE = 5
SEED = Path(__file__).with_name("seed.json")
SCOPE = ("plan_id", "target_id", "instance_id")


def fixture_id(value, kind):
    return isinstance(value, str) and re.fullmatch(
        rf"fixture-{kind}-[a-z0-9]+(?:-[a-z0-9]+)*", value
    ) is not None


def valid_tick(value):
    return type(value) is int and value >= 0


def valid_scope(record):
    return (
        isinstance(record, dict)
        and fixture_id(record.get("plan_id"), "plan")
        and fixture_id(record.get("target_id"), "target")
        and fixture_id(record.get("instance_id"), "instance")
    )


def approval_problem(request, approval):
    if approval is None:
        return "approval_missing"
    if not valid_scope(approval) or (
        not fixture_id(approval.get("action"), "action")
        or not valid_tick(approval.get("issued_at"))
        or not valid_tick(approval.get("opens_at"))
        or not valid_tick(approval.get("expires_at"))
        or max(approval["issued_at"], approval["opens_at"]) >= approval["expires_at"]
    ):
        return "approval_malformed"
    if any(approval[key] != request[key] for key in (*SCOPE, "action")):
        return "approval_scope_mismatch"
    now = request["evaluated_at"]
    if not request["planned_at"] <= approval["issued_at"] <= now:
        return "approval_issue_time_invalid"
    if now < approval["opens_at"]:
        return "approval_window_not_open"
    if now >= approval["expires_at"]:
        return "approval_expired"
    return None


def evaluate(request, approval, recheck):
    """Return a review decision for one fictional restart request."""
    if not valid_scope(request) or (
        request.get("action") != "fixture-action-restart"
        or not valid_tick(request.get("planned_at"))
        or not valid_tick(request.get("planned_sessions"))
        or not valid_tick(request.get("evaluated_at"))
        or request["planned_at"] > request["evaluated_at"]
    ):
        return "HOLD", "request_malformed"
    problem = approval_problem(request, approval)
    if problem:
        return "HOLD", problem

    if recheck is None:
        return "HOLD", "recheck_missing"
    if not valid_scope(recheck) or (
        type(recheck.get("complete")) is not bool
        or not valid_tick(recheck.get("observed_at"))
        or not valid_tick(recheck.get("active_sessions"))
    ):
        return "HOLD", "recheck_malformed"
    if any(recheck[key] != request[key] for key in SCOPE):
        return "HOLD", "recheck_scope_mismatch"
    if not recheck["complete"]:
        return "HOLD", "recheck_incomplete"

    observed_at = recheck["observed_at"]
    if (
        observed_at <= request["planned_at"]
        or observed_at < max(approval["issued_at"], approval["opens_at"])
    ):
        return "HOLD", "recheck_predates_start_window"
    age = request["evaluated_at"] - observed_at
    if not 0 <= age <= MAX_RECHECK_AGE:
        return "HOLD", "recheck_outside_freshness_window"
    if recheck["active_sessions"] > 0:
        return "DEFER", "active_sessions_present"
    return "READY_FOR_REVIEW", "approved_target_rechecked_empty"


def replay(fixture):
    if not isinstance(fixture, dict) or fixture.get("fictional") is not True:
        raise ValueError("expected a fictional fixture")
    request = fixture["request"]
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
        decision, reason = evaluate(request, case["approval"], case["recheck"])
        observed = {"decision": decision, "reason": reason}
        results.append({
            "case": case_id,
            **observed,
            "matches_expected": observed == case["expected"],
        })

    return {
        "fictional_fixture": True,
        "execution_performed": False,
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
