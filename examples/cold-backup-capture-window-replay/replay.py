"""Check fictional evidence that a backup was captured while storage was idle."""

import json
import re
from pathlib import Path

SEED = Path(__file__).with_name("seed.json")
SCOPE = ("run_id", "volume_id")


def fixture_id(value, kind):
    return isinstance(value, str) and re.fullmatch(
        rf"fixture-{kind}-[a-z0-9]+(?:-[a-z0-9]+)*", value
    ) is not None


def valid_tick(value):
    return type(value) is int and value >= 0


def valid_scope(record):
    return (
        isinstance(record, dict)
        and fixture_id(record.get("run_id"), "run")
        and fixture_id(record.get("volume_id"), "volume")
    )


def valid_checkpoint(record):
    return valid_scope(record) and fixture_id(record.get("checkpoint_id"), "checkpoint")


def capture_problem(request, shutdown, capture):
    if shutdown is None:
        return "shutdown_missing"
    if not valid_checkpoint(shutdown) or (
        type(shutdown.get("confirmed")) is not bool
        or not valid_tick(shutdown.get("exited_at"))
    ):
        return "shutdown_malformed"
    if any(shutdown[key] != request[key] for key in SCOPE):
        return "shutdown_scope_mismatch"
    if shutdown["checkpoint_id"] != request["checkpoint_id"]:
        return "shutdown_checkpoint_mismatch"
    if not shutdown["confirmed"]:
        return "shutdown_unconfirmed"
    if capture is None:
        return "capture_missing"
    if not valid_checkpoint(capture) or (
        type(capture.get("completed")) is not bool
        or not valid_tick(capture.get("started_at"))
        or not valid_tick(capture.get("finished_at"))
        or not capture["started_at"] < capture["finished_at"] <= request["evaluated_at"]
    ):
        return "capture_malformed"
    if any(capture[key] != request[key] for key in SCOPE):
        return "capture_scope_mismatch"
    if capture["checkpoint_id"] != shutdown["checkpoint_id"]:
        return "capture_checkpoint_mismatch"
    if not capture["completed"]:
        return "capture_incomplete"
    if capture["started_at"] <= shutdown["exited_at"]:
        return "capture_started_before_confirmed_stop"
    return None


def valid_writer_interval(interval, through):
    if not isinstance(interval, dict) or (
        not fixture_id(interval.get("writer_id"), "writer")
        or not valid_tick(interval.get("started_at"))
        or interval["started_at"] > through
        or "stopped_at" not in interval
    ):
        return False
    stop = interval["stopped_at"]
    return stop is None or (
        valid_tick(stop) and interval["started_at"] <= stop <= through
    )


def coverage_problem(request, capture, coverage):
    if coverage is None:
        return "coverage_missing"
    if not valid_scope(coverage) or (
        type(coverage.get("complete")) is not bool
        or not valid_tick(coverage.get("observed_from"))
        or not valid_tick(coverage.get("observed_through"))
        or not isinstance(coverage.get("writer_intervals"), list)
        or coverage["observed_from"] > coverage["observed_through"]
        or coverage["observed_through"] > request["evaluated_at"]
    ):
        return "coverage_malformed"
    if any(coverage[key] != request[key] for key in SCOPE):
        return "coverage_scope_mismatch"
    if (
        not coverage["complete"]
        or coverage["observed_from"] > capture["started_at"]
        or coverage["observed_through"] < capture["finished_at"]
    ):
        return "capture_not_fully_observed"

    intervals = coverage["writer_intervals"]
    if any(
        not valid_writer_interval(interval, coverage["observed_through"])
        for interval in intervals
    ):
        return "writer_interval_malformed"
    for interval in intervals:
        stop = interval["stopped_at"]
        if interval["started_at"] <= capture["finished_at"] and (
            stop is None or stop >= capture["started_at"]
        ):
            return "writer_active_during_capture"
    return None


def evaluate(request, shutdown, capture, coverage):
    """Return a review decision for the supplied fictional evidence."""
    if not valid_checkpoint(request) or not valid_tick(request.get("evaluated_at")):
        return "HOLD", "request_malformed"
    problem = capture_problem(request, shutdown, capture)
    if problem:
        return "HOLD", problem
    problem = coverage_problem(request, capture, coverage)
    if problem:
        return "HOLD", problem
    return "READY_FOR_REVIEW", "stopped_capture_window_verified"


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
        decision, reason = evaluate(
            request, case["shutdown"], case["capture"], case["coverage"]
        )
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
