"""Replay storage headroom decisions from fictional filesystem measurements."""

import json
from pathlib import Path


SEED = Path(__file__).resolve().with_name("seed.json")


def measured_available(sample, target):
    if not isinstance(sample, dict) or sample.get("filesystem_id") != target:
        return None
    blocks = sample.get("f_bavail")
    fragment_size = sample.get("f_frsize")
    if type(blocks) is not int or blocks < 0 or type(fragment_size) is not int or fragment_size <= 0:
        return None
    return blocks * fragment_size


def assess(policy, case):
    target = policy["filesystem_id"]
    minimum = policy["minimum_available_bytes"]
    if not isinstance(target, str) or not target or type(minimum) is not int or minimum <= 0:
        raise ValueError("The fixture needs a filesystem identity and a positive integer minimum")

    before = measured_available(case.get("before"), target)
    after = measured_available(case.get("after"), target)
    estimate = case.get("reclaimable_estimate_bytes")
    if before is None or after is None:
        return {
            "decision": "HOLD",
            "reason": "target_headroom_unverified",
            "target_available_bytes": None,
            "measured_change_bytes": None,
            "reclaimable_estimate_bytes": estimate,
        }

    enough = after >= minimum
    return {
        "decision": "READY" if enough else "HOLD",
        "reason": "minimum_met" if enough else "below_minimum",
        "target_available_bytes": after,
        "measured_change_bytes": after - before,
        "reclaimable_estimate_bytes": estimate,
    }


def main():
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    cases = seed["cases"]
    actual = {name: assess(seed["policy"], case) for name, case in cases.items()}
    expected = {name: case["expected"] for name, case in cases.items()}
    passed = actual == expected
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": actual}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
