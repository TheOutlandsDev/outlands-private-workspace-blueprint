"""Classify fictional boot observations and reported collection gaps."""

import json
import re
from pathlib import Path

MAX_SAMPLE_AGE = 60
SEED = Path(__file__).with_name("seed.json")


def fixture_id(value, kind):
    return isinstance(value, str) and re.fullmatch(
        rf"fixture-{kind}-[a-z0-9]+(?:-[a-z0-9]+)*", value
    ) is not None


def valid_tick(value):
    return type(value) is int and value >= 0


def valid_sample(sample):
    return (
        isinstance(sample, dict)
        and fixture_id(sample.get("host_id"), "host")
        and fixture_id(sample.get("boot_id"), "boot")
        and valid_tick(sample.get("observed_at"))
        and valid_tick(sample.get("uptime"))
    )


def evaluate(window, before, after, collection):
    """Return the decision and reason supported by a pair of fictional readings."""
    if not isinstance(window, dict) or (
        not fixture_id(window.get("host_id"), "host")
        or not valid_tick(window.get("evaluated_at"))
    ):
        return "UNKNOWN", "window_malformed"
    if before is None or after is None:
        return "UNKNOWN", "sample_missing"
    if not valid_sample(before) or not valid_sample(after):
        return "UNKNOWN", "sample_malformed"
    if before["host_id"] != window["host_id"] or after["host_id"] != window["host_id"]:
        return "UNKNOWN", "host_mismatch"

    first_tick, last_tick = before["observed_at"], after["observed_at"]
    if first_tick >= last_tick:
        return "UNKNOWN", "sample_order_invalid"
    now = window["evaluated_at"]
    if last_tick > now or now - first_tick > MAX_SAMPLE_AGE:
        return "UNKNOWN", "sample_outside_window"

    elapsed = last_tick - first_tick
    if before["boot_id"] != after["boot_id"]:
        if after["uptime"] >= elapsed:
            return "UNKNOWN", "new_boot_timing_conflicts"
        return "REBOOT_CONFIRMED", "new_boot_within_interval"

    if after["uptime"] - before["uptime"] != elapsed:
        return "UNKNOWN", "same_boot_uptime_conflicts"
    if collection == "gap":
        return "COLLECTION_GAP", "gap_reported_with_same_boot"
    if collection == "complete":
        return "SAME_BOOT", "same_boot_across_samples"
    return "UNKNOWN", "collection_status_unverified"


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
        decision, reason = evaluate(
            case["window"], case["before"], case["after"], case["collection"]
        )
        observed = {"decision": decision, "reason": reason}
        results.append({
            "case": case_id,
            **observed,
            "matches_expected": observed == case["expected"],
        })

    return {
        "fictional_fixture": True,
        "live_checks_performed": False,
        "reboot_cause": "not_assessed",
        "service_availability": "not_assessed",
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
