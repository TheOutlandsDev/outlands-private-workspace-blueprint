"""Evaluate fictional admission records offline."""

import json
from pathlib import Path
import re

IDENTITY_SOURCE = "fixture-identity-verifier"
NETWORK_SOURCE = "fixture-site-observer"
IDENTITY_MAX_AGE = 30
NETWORK_MAX_AGE = 10
SEED = Path(__file__).with_name("seed.json")


def fixture_id(value, kind):
    return isinstance(value, str) and re.fullmatch(
        rf"fixture-{kind}-[a-z0-9-]+", value
    ) is not None


def evidence_problem(record, source, request, max_age):
    if record is None:
        return "missing"
    if not isinstance(record, dict):
        return "malformed"
    observed_at = record.get("observed_at")
    if (
        type(observed_at) is not int
        or observed_at < 0
        or not fixture_id(record.get("device"), "device")
        or not fixture_id(record.get("request_id"), "request")
    ):
        return "malformed"
    if record.get("source") != source:
        return "untrusted_source"
    if record["request_id"] != request["id"]:
        return "request_mismatch"
    if not 0 <= request["evaluated_at"] - observed_at <= max_age:
        return "outside_freshness_window"
    return None


def evaluate(enrolled_devices, request, identity, network):
    """Return a policy decision and reason for a fictional request."""
    if (
        not isinstance(request, dict)
        or not fixture_id(request.get("id"), "request")
        or type(request.get("evaluated_at")) is not int
        or request["evaluated_at"] < 0
    ):
        return "HOLD", "request_malformed"
    problem = evidence_problem(identity, IDENTITY_SOURCE, request, IDENTITY_MAX_AGE)
    if problem:
        return "HOLD", f"identity_{problem}"
    if identity["device"] not in enrolled_devices:
        return "DENY", "device_not_enrolled"

    problem = evidence_problem(network, NETWORK_SOURCE, request, NETWORK_MAX_AGE)
    if problem:
        return "HOLD", f"network_{problem}"
    if network["device"] != identity["device"]:
        return "HOLD", "network_device_mismatch"
    if network.get("location") == "remote":
        return "DENY", "remote_path"
    if network.get("location") != "local":
        return "HOLD", "network_location_unknown"
    return "ALLOW", "enrolled_device_on_local_path"


def replay(fixture):
    if not isinstance(fixture, dict) or fixture.get("fictional") is not True:
        raise ValueError("expected a fictional fixture")
    enrolled = fixture["enrolled_devices"]
    cases = fixture["cases"]
    if not isinstance(enrolled, list) or not all(
        fixture_id(device, "device") for device in enrolled
    ):
        raise ValueError("invalid fixture enrollment")
    if not isinstance(cases, list) or not cases:
        raise ValueError("expected fixture cases")

    results = []
    for case in cases:
        decision, reason = evaluate(
            enrolled, case["request"], case["identity"], case["network"]
        )
        observed = {"decision": decision, "reason": reason}
        results.append({
            "case": case["id"],
            **observed,
            "matches_expected": observed == case["expected"],
        })

    return {
        "fictional_fixture": True,
        "live_access_changed": False,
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
