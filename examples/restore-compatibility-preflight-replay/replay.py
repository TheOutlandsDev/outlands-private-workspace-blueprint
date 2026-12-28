"""Compare fictional backup requirements with a candidate runtime inventory."""

import json
import re
from pathlib import Path

MAX_INVENTORY_AGE = 20
SEED = Path(__file__).with_name("seed.json")
BUILD = ("runtime_id", "version")


def matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def fixture_id(value, kind):
    return matches(value, rf"fixture-{kind}-[a-z0-9]+(?:-[a-z0-9]+)*")


def valid_version(value):
    return matches(value, r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")


def valid_tick(value):
    return type(value) is int and value >= 0


def valid_build(record):
    return (
        isinstance(record, dict)
        and fixture_id(record.get("runtime_id"), "runtime")
        and valid_version(record.get("version"))
    )


def dependency_index(records):
    """Return exact pins by ID, or None if the declared list is unusable."""
    if not isinstance(records, list):
        return None
    pins = {}
    for record in records:
        if not isinstance(record, dict) or (
            not fixture_id(record.get("id"), "dependency")
            or not valid_version(record.get("version"))
            or not matches(record.get("sha256"), r"[0-9a-f]{64}")
        ):
            return None
        name = record["id"]
        if name in pins:
            return None
        pins[name] = (record["version"], record["sha256"])
    return pins


def assessment(decision, reason, dependency=None):
    return {"decision": decision, "reason": reason, "dependency_id": dependency}


def evaluate(plan, manifest, runtime, inventory):
    """Return a scratch-restore preflight decision for the declared evidence."""
    if not valid_build(plan) or (
        not fixture_id(plan.get("backup_id"), "backup")
        or not valid_tick(plan.get("evaluated_at"))
    ):
        return assessment("HOLD", "plan_malformed")
    if manifest is None:
        return assessment("HOLD", "manifest_missing")
    if not isinstance(manifest, dict) or (
        not fixture_id(manifest.get("backup_id"), "backup")
        or not fixture_id(manifest.get("format_id"), "format")
    ):
        return assessment("HOLD", "manifest_malformed")
    if manifest["backup_id"] != plan["backup_id"]:
        return assessment("HOLD", "manifest_backup_mismatch")
    expected_pins = dependency_index(manifest.get("dependencies"))
    if expected_pins is None:
        return assessment("HOLD", "manifest_dependencies_invalid")

    if runtime is None:
        return assessment("HOLD", "runtime_evidence_missing")
    if not valid_build(runtime) or (
        not isinstance(runtime.get("readable_formats"), list)
        or any(not fixture_id(value, "format") for value in runtime["readable_formats"])
    ):
        return assessment("HOLD", "runtime_evidence_malformed")
    if any(runtime[key] != plan[key] for key in BUILD):
        return assessment("HOLD", "runtime_build_mismatch")
    if manifest["format_id"] not in runtime["readable_formats"]:
        return assessment("HOLD", "save_format_unsupported")

    if inventory is None:
        return assessment("HOLD", "inventory_missing")
    if not valid_build(inventory) or (
        type(inventory.get("complete")) is not bool
        or not valid_tick(inventory.get("observed_at"))
    ):
        return assessment("HOLD", "inventory_malformed")
    if any(inventory[key] != runtime[key] for key in BUILD):
        return assessment("HOLD", "inventory_build_mismatch")
    if not inventory["complete"]:
        return assessment("HOLD", "inventory_incomplete")
    age = plan["evaluated_at"] - inventory["observed_at"]
    if not 0 <= age <= MAX_INVENTORY_AGE:
        return assessment("HOLD", "inventory_outside_freshness_window")
    observed_pins = dependency_index(inventory.get("dependencies"))
    if observed_pins is None:
        return assessment("HOLD", "inventory_dependencies_invalid")

    for name in sorted(expected_pins):
        if name not in observed_pins:
            return assessment("HOLD", "required_dependency_missing", name)
        version, digest = expected_pins[name]
        observed_version, observed_digest = observed_pins[name]
        if observed_version != version:
            return assessment("HOLD", "dependency_version_mismatch", name)
        if observed_digest != digest:
            return assessment("HOLD", "dependency_checksum_mismatch", name)
    return assessment("READY_FOR_SCRATCH_RESTORE", "declared_format_and_pins_match")


def replay(fixture):
    if not isinstance(fixture, dict) or fixture.get("fictional") is not True:
        raise ValueError("expected a fictional fixture")
    plan = fixture["plan"]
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
        observed = evaluate(plan, case["manifest"], case["runtime"], case["inventory"])
        results.append({
            "case": case_id,
            **observed,
            "matches_expected": observed == case["expected"],
        })

    return {
        "fictional_fixture": True,
        "restore_performed": False,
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
