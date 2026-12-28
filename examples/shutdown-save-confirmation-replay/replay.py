"""Check fictional final-save and shutdown receipts before cold backup review."""

import json
import re
from pathlib import Path

MAX_RUNTIME_AGE = 10
SEED = Path(__file__).with_name("seed.json")
SCOPE = ("run_id", "instance_id")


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
        and fixture_id(record.get("instance_id"), "instance")
    )


def save_problem(request, save):
    if save is None:
        return "save_missing"
    if not valid_scope(save) or (
        not fixture_id(save.get("checkpoint_id"), "checkpoint")
        or type(save.get("committed")) is not bool
        or not valid_tick(save.get("committed_at"))
    ):
        return "save_malformed"
    if any(save[key] != request[key] for key in SCOPE):
        return "save_scope_mismatch"
    if save["checkpoint_id"] != request["checkpoint_id"]:
        return "save_checkpoint_mismatch"
    if not request["requested_at"] <= save["committed_at"] <= request["evaluated_at"]:
        return "save_outside_shutdown_window"
    if not save["committed"]:
        return "save_commit_unverified"
    return None


def valid_runtime(runtime):
    if not valid_scope(runtime) or not valid_tick(runtime.get("observed_at")):
        return False
    if runtime.get("state") == "running":
        return all(runtime.get(key) is None for key in ("exit_kind", "exited_at", "exit_code"))
    return (
        runtime.get("state") == "exited"
        and runtime.get("exit_kind") in ("graceful", "forced")
        and valid_tick(runtime.get("exited_at"))
        and valid_tick(runtime.get("exit_code"))
    )


def evaluate(request, save, runtime):
    """Return a backup review decision for the supplied fictional evidence."""
    if not valid_scope(request) or (
        not fixture_id(request.get("checkpoint_id"), "checkpoint")
        or not valid_tick(request.get("requested_at"))
        or not valid_tick(request.get("evaluated_at"))
        or request["requested_at"] > request["evaluated_at"]
    ):
        return "HOLD", "request_malformed"
    problem = save_problem(request, save)
    if problem:
        return "HOLD", problem

    if runtime is None:
        return "HOLD", "runtime_observation_missing"
    if not valid_runtime(runtime):
        return "HOLD", "runtime_observation_malformed"
    if any(runtime[key] != request[key] for key in SCOPE):
        return "HOLD", "runtime_scope_mismatch"
    observed_at = runtime["observed_at"]
    if not 0 <= request["evaluated_at"] - observed_at <= MAX_RUNTIME_AGE:
        return "HOLD", "runtime_observation_outside_freshness_window"
    if observed_at < save["committed_at"]:
        return "HOLD", "runtime_observation_predates_save"
    if runtime["state"] == "running":
        return "PENDING", "saved_instance_still_running"

    exited_at = runtime["exited_at"]
    if not request["requested_at"] <= exited_at <= observed_at:
        return "HOLD", "exit_outside_shutdown_window"
    if runtime["exit_kind"] == "forced":
        return "HOLD", "forced_exit"
    if runtime["exit_code"] != 0:
        return "HOLD", "unsuccessful_exit"
    if exited_at < save["committed_at"]:
        return "HOLD", "exit_predates_save"
    return "READY_FOR_BACKUP_REVIEW", "final_save_and_graceful_exit_confirmed"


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
        decision, reason = evaluate(request, case["save"], case["runtime"])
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
