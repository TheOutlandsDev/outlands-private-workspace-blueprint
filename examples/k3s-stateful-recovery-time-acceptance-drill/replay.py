"""Measure fictional service recovery from disruption to verified client readback."""

import hashlib
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "verified_read_at_five_minute_limit": ("pass", "recovery_time_met", 300),
    "verified_read_is_late_despite_earlier_readiness": ("blocked", "recovery_time_exceeded", 360),
    "only_prior_workload_readback": ("hold", "verified_replacement_readback_missing", None),
}


def same_recovery(record, plan):
    return (
        record.get("observer") == plan["observer"]
        and record.get("recovery_id") == plan["recovery_id"]
    )


def preview(plan, evidence, now):
    disruption = evidence.get("disruption", {})
    started = disruption.get("observed_at")
    if (
        not same_recovery(disruption, plan)
        or type(started) is not int
        or not 0 <= started <= now
    ):
        return "hold", "disruption_unverified", None

    readiness = evidence.get("readiness", {})
    ready_at = readiness.get("observed_at")
    if (
        not same_recovery(readiness, plan)
        or readiness.get("replacement") != plan["replacement"]
        or readiness.get("ready") is not True
        or type(ready_at) is not int
        or not started <= ready_at <= now
    ):
        return "hold", "replacement_readiness_unverified", None

    first_read = min(
        (
            read["observed_at"] for read in evidence.get("readbacks", [])
            if same_recovery(read, plan)
            and read.get("client") == plan["client"]
            and read.get("replacement") == plan["replacement"]
            and read.get("checkpoint") == plan["checkpoint"]
            and read.get("result") == "success"
            and type(read.get("observed_at")) is int
            and ready_at <= read["observed_at"] <= now
        ),
        default=None,
    )
    if first_read is None:
        return "hold", "verified_replacement_readback_missing", None

    elapsed = first_read - started
    if elapsed > plan["max_recovery_time_seconds"]:
        return "blocked", "recovery_time_exceeded", elapsed
    return "pass", "recovery_time_met", elapsed


def main():
    original = SEED.read_bytes()
    seed = json.loads(original)
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], case["evidence"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    fixture_hash = hashlib.sha256(original).hexdigest()
    if hashlib.sha256(SEED.read_bytes()).hexdigest() != fixture_hash:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason, "recovery_seconds": elapsed}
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
