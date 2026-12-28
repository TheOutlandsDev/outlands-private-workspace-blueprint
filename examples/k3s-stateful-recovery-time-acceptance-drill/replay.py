"""Measure fictional recovery time from disruption to a verified client readback."""

import hashlib
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "client_readback_at_five_minute_target": ("pass", "within_recovery_time_target", 300),
    "replacement_ready_but_client_readback_is_late": ("blocked", "recovery_time_target_exceeded", 360),
    "readback_from_former_workload": ("hold", "client_readback_unverified", None),
    "readback_from_wrong_volume": ("hold", "client_readback_unverified", None),
}


def scope_matches(plan, record):
    return all(record.get(key) == plan[key] for key in ("recovery", "observer", "replacement"))


def successful_read_time(plan, record, ready_at, captured_at):
    if not isinstance(record, dict) or not scope_matches(plan, record):
        return None
    observed_at = record.get("observed_at")
    if (
        record.get("client") != plan["client"]
        or record.get("checkpoint") != plan["checkpoint"]
        or record.get("result") != "success"
        or type(observed_at) is not int
        or not ready_at <= observed_at <= captured_at
    ):
        return None
    return observed_at


def preview(plan, evidence, now):
    started_at = plan["disruption_at"]
    capture = evidence.get("client_capture")
    if not isinstance(capture, dict) or not isinstance(capture.get("observations"), list):
        return "hold", "client_capture_unverified", None
    captured_at = capture.get("observed_at")
    if (
        capture.get("observer") != plan["observer"]
        or capture.get("recovery") != plan["recovery"]
        or capture.get("complete") is not True
        or capture.get("from_at") != started_at
        or type(captured_at) is not int
        or not started_at <= captured_at <= now
    ):
        return "hold", "client_capture_unverified", None

    ready = evidence.get("replacement_ready")
    if not isinstance(ready, dict):
        return "hold", "replacement_readiness_unverified", None
    ready_at = ready.get("observed_at")
    if (
        not scope_matches(plan, ready)
        or ready.get("ready") is not True
        or type(ready_at) is not int
        or not started_at <= ready_at <= captured_at
    ):
        return "hold", "replacement_readiness_unverified", None

    successful_times = []
    for record in capture["observations"]:
        observed_at = successful_read_time(plan, record, ready_at, captured_at)
        if observed_at is not None:
            successful_times.append(observed_at)
    if not successful_times:
        return "hold", "client_readback_unverified", None

    elapsed = min(successful_times) - started_at
    if elapsed > plan["target_seconds"]:
        return "blocked", "recovery_time_target_exceeded", elapsed
    return "pass", "within_recovery_time_target", elapsed


def main():
    original = SEED.read_bytes()
    fixture_hash = hashlib.sha256(original).hexdigest()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], case["evidence"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    if hashlib.sha256(SEED.read_bytes()).hexdigest() != fixture_hash:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason, "elapsed_seconds": elapsed}
            for name, (decision, reason, elapsed) in outcomes.items()
        ],
        "fixture_sha256": fixture_hash,
        "fixture_hash_unchanged": True,
        "live_probes": 0,
        "live_restores": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
