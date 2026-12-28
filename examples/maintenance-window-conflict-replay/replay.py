"""Assess fictional maintenance windows for conflicts on a shared volume."""

import json
import re
from pathlib import Path

MAX_INVENTORY_AGE = 15
SEED = Path(__file__).with_name("seed.json")


def fixture_id(value, kind):
    return isinstance(value, str) and re.fullmatch(
        rf"fixture-{kind}-[a-z0-9]+(?:-[a-z0-9]+)*", value
    ) is not None


def valid_tick(value):
    return type(value) is int and value >= 0


def valid_window(record):
    return (
        isinstance(record, dict)
        and fixture_id(record.get("volume_id"), "volume")
        and valid_tick(record.get("start"))
        and valid_tick(record.get("end"))
        and record["start"] < record["end"]
    )


def assessment(decision, reason, jobs=()):
    return {"decision": decision, "reason": reason, "jobs": sorted(jobs)}


def job_state_unverified(job, observed_at, now):
    completed = job.get("completed_at")
    if job["state"] == "finished":
        return not valid_tick(completed) or not job["start"] <= completed <= observed_at
    if completed is not None:
        return True
    return job["state"] == "scheduled" and job["start"] < now


def evaluate(request, inventory):
    """Return a planning decision and the relevant fictional job IDs."""
    if not valid_window(request) or (
        not valid_tick(request.get("evaluated_at"))
        or request["evaluated_at"] > request["start"]
    ):
        return assessment("HOLD", "request_window_invalid")
    if inventory is None:
        return assessment("HOLD", "inventory_missing")
    if not isinstance(inventory, dict) or (
        type(inventory.get("complete")) is not bool
        or not isinstance(inventory.get("jobs"), list)
        or not valid_tick(inventory.get("observed_at"))
    ):
        return assessment("HOLD", "inventory_malformed")
    if not inventory["complete"]:
        return assessment("HOLD", "inventory_incomplete")

    now, observed_at = request["evaluated_at"], inventory["observed_at"]
    if not 0 <= now - observed_at <= MAX_INVENTORY_AGE:
        return assessment("HOLD", "inventory_outside_freshness_window")
    jobs = inventory["jobs"]
    if any(
        not valid_window(job)
        or not fixture_id(job.get("job_id"), "job")
        or job.get("state") not in ("scheduled", "running", "finished")
        for job in jobs
    ):
        return assessment("HOLD", "job_malformed")
    if len({job["job_id"] for job in jobs}) != len(jobs):
        return assessment("HOLD", "duplicate_job")

    relevant = [job for job in jobs if job["volume_id"] == request["volume_id"]]
    unverified = [
        job["job_id"] for job in relevant if job_state_unverified(job, observed_at, now)
    ]
    if unverified:
        return assessment("HOLD", "job_state_unverified", unverified)

    conflicts = [
        job["job_id"]
        for job in relevant
        if job["state"] == "running"
        or (
            job["state"] == "scheduled"
            and job["start"] < request["end"]
            and request["start"] < job["end"]
        )
    ]
    if conflicts:
        return assessment("DEFER", "shared_volume_conflict", conflicts)
    return assessment("READY_FOR_REVIEW", "volume_window_clear")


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
        observed = evaluate(request, case["inventory"])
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
