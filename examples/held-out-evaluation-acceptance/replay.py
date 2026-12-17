"""Apply a frozen rubric to fictional held-out evaluation results."""

import json
from pathlib import Path


def unique_keys(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("DUPLICATE_JSON_KEY")
        fields[key] = value
    return fields


def evaluate(rubric, results):
    checks = rubric["checks"]
    threshold = rubric["minimum_passes"]
    if (not isinstance(checks, dict) or not checks
            or any(type(mandatory) is not bool for mandatory in checks.values())
            or type(threshold) is not int or not 1 <= threshold <= len(checks)):
        raise ValueError("INVALID_RUBRIC")
    if (not isinstance(results, dict) or results.keys() - checks.keys()
            or any(outcome not in ("pass", "fail") for outcome in results.values())):
        raise ValueError("INVALID_RESULTS")

    missing = sorted(checks.keys() - results.keys())
    mandatory_failures = sorted(
        check for check, mandatory in checks.items()
        if mandatory and results.get(check) == "fail"
    )
    passed = sum(outcome == "pass" for outcome in results.values())
    if missing:
        status, reason = "incomplete", "MISSING_CHECK_RESULT"
    elif mandatory_failures:
        status, reason = "rejected", "MANDATORY_CHECK_FAILED"
    elif passed < threshold:
        status, reason = "rejected", "BELOW_THRESHOLD"
    else:
        status, reason = "accepted", "RUBRIC_PASSED"

    return {
        "status": status,
        "reason": reason,
        "passed_checks": passed,
        "reported_checks": len(results),
        "expected_checks": len(checks),
        "missing_checks": missing,
        "failed_mandatory_checks": mandatory_failures,
    }


def main():
    fixture = Path(__file__).with_name("seed.json")
    seed = json.loads(fixture.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    rubric = seed["rubric"]
    observations = []
    for case in seed["cases"]:
        result = evaluate(rubric, case["results"])
        if result != case["expected"]:
            raise SystemExit(f"FAIL: {case['name']}")
        observations.append({"case": case["name"], **result})
    print(json.dumps({
        "rubric": rubric["id"],
        "minimum_passes": rubric["minimum_passes"],
        "cases": observations,
    }, indent=2))


if __name__ == "__main__":
    main()
