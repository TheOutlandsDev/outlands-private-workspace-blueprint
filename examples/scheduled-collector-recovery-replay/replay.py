"""Verify fictional scheduled collector receipts and snapshot bytes offline."""

import hashlib
import json
import re
from pathlib import Path

MAX_SNAPSHOT_AGE = 30
SEED = Path(__file__).with_name("seed.json")


def fixture_id(value, kind):
    return isinstance(value, str) and re.fullmatch(
        rf"fixture-{kind}-[a-z0-9]+(?:-[a-z0-9]+)*", value
    ) is not None


def valid_tick(value):
    return type(value) is int and value >= 0


def valid_window(window):
    return (
        isinstance(window, dict)
        and fixture_id(window.get("run_id"), "run")
        and fixture_id(window.get("source_id"), "source")
        and fixture_id(window.get("previous_snapshot_id"), "snapshot")
        and valid_tick(window.get("repaired_at"))
        and valid_tick(window.get("evaluated_at"))
        and window["repaired_at"] <= window["evaluated_at"]
    )


def valid_receipt(receipt):
    return (
        isinstance(receipt, dict)
        and fixture_id(receipt.get("run_id"), "run")
        and fixture_id(receipt.get("source_id"), "source")
        and receipt.get("trigger") in ("manual", "scheduled")
        and receipt.get("outcome") in ("success", "failed")
        and valid_tick(receipt.get("started_at"))
        and valid_tick(receipt.get("finished_at"))
        and receipt["started_at"] <= receipt["finished_at"]
    )


def snapshot_problem(window, receipt, snapshot):
    if not isinstance(snapshot, dict) or (
        not fixture_id(snapshot.get("snapshot_id"), "snapshot")
        or not fixture_id(snapshot.get("run_id"), "run")
        or not fixture_id(snapshot.get("source_id"), "source")
        or not valid_tick(snapshot.get("captured_at"))
        or not isinstance(snapshot.get("payload"), str)
    ):
        return "snapshot_malformed"
    if snapshot["run_id"] != receipt["run_id"]:
        return "snapshot_wrong_run"
    if snapshot["source_id"] != window["source_id"]:
        return "snapshot_wrong_source"
    snapshot_id = snapshot["snapshot_id"]
    if snapshot_id != receipt["snapshot_id"]:
        return "snapshot_reference_mismatch"
    if snapshot_id == window["previous_snapshot_id"]:
        return "snapshot_reused"
    captured = snapshot["captured_at"]
    if not receipt["started_at"] <= captured <= receipt["finished_at"]:
        return "snapshot_outside_run"
    if window["evaluated_at"] - captured > MAX_SNAPSHOT_AGE:
        return "snapshot_stale"
    try:
        payload = snapshot["payload"].encode("utf-8")
    except UnicodeEncodeError:
        return "snapshot_malformed"
    if len(payload) != receipt["byte_count"]:
        return "snapshot_size_mismatch"
    if hashlib.sha256(payload).hexdigest() != receipt["sha256"]:
        return "snapshot_checksum_mismatch"
    return None


def evaluate(window, receipt, snapshot):
    """Return the recovery decision supported by one fictional evidence set."""
    if not valid_window(window):
        return "HOLD", "window_malformed"
    if receipt is None:
        return "PENDING", "scheduled_receipt_missing"
    if not valid_receipt(receipt):
        return "HOLD", "receipt_malformed"
    if receipt["trigger"] == "manual":
        return "PENDING", "manual_run_only"
    if receipt["run_id"] != window["run_id"]:
        return "HOLD", "receipt_wrong_run"
    if receipt["source_id"] != window["source_id"]:
        return "HOLD", "receipt_wrong_source"
    if (
        receipt["started_at"] <= window["repaired_at"]
        or receipt["finished_at"] > window["evaluated_at"]
    ):
        return "HOLD", "receipt_outside_recovery_window"
    if receipt["outcome"] == "failed":
        return "HOLD", "scheduled_run_failed"

    digest = receipt.get("sha256")
    if (
        not fixture_id(receipt.get("snapshot_id"), "snapshot")
        or not valid_tick(receipt.get("byte_count"))
        or receipt["byte_count"] == 0
        or not isinstance(digest, str)
        or re.fullmatch(r"[0-9a-f]{64}", digest) is None
    ):
        return "HOLD", "snapshot_claim_malformed"
    if snapshot is None:
        return "HOLD", "snapshot_missing"
    problem = snapshot_problem(window, receipt, snapshot)
    if problem:
        return "HOLD", problem
    return "VERIFIED", "scheduled_snapshot_verified"


def replay(fixture):
    if not isinstance(fixture, dict) or fixture.get("fictional") is not True:
        raise ValueError("expected a fictional fixture")
    window = fixture["window"]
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
        decision, reason = evaluate(window, case["receipt"], case["snapshot"])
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
