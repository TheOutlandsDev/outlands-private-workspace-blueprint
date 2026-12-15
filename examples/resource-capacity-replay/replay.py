"""Verify and display fictional worker capacity decisions."""
import argparse
import json
from pathlib import Path
import runpy
import sys


HERE = Path(__file__).resolve().parent
HEADROOM = HERE.parent / "storage-headroom" / "replay.py"
CASES = ("eligible_worker", "draining_worker", "unverified_target")
DECISION_FIELDS = ("decision", "reason", "available_bytes", "existing_lease")


def assess(sample, minimum, measured_available):
    worker = sample["worker"]
    state = sample["worker_state"]
    target = sample["target_filesystem"]
    lease = sample["existing_lease"]
    if not all(isinstance(value, str) and value for value in (worker, target)):
        raise ValueError("Worker and target volume identifiers must be nonempty strings.")
    if state not in ("ready", "draining"):
        raise ValueError("Worker state must be ready or draining.")
    if lease is not None and (not isinstance(lease, str) or not lease):
        raise ValueError("An existing lease needs a nonempty identifier.")

    available = measured_available(sample.get("reading"), target)
    if state == "draining":
        reason = "worker_draining"
    elif available is None:
        reason = "target_headroom_unverified"
    elif available < minimum:
        reason = "below_minimum"
    else:
        reason = "minimum_met"

    return {
        "worker": worker,
        "worker_state": state,
        "target_filesystem": target,
        "existing_lease": lease,
        "available_bytes": available,
        "decision": "eligible" if reason == "minimum_met" else "hold",
        "reason": reason,
    }


def check_fixture(seed):
    minimum = seed["job"]["required_bytes"]
    if type(minimum) is not int or minimum <= 0:
        raise ValueError("The fictional job requires a positive integer byte threshold.")
    cases = seed["cases"]
    if cases.keys() != set(CASES):
        raise ValueError("Expected the three seeded worker cases.")
    measure = runpy.run_path(str(HEADROOM))["measured_available"]
    results = []
    for name in CASES:
        case = cases[name]
        result = assess(case["sample"], minimum, measure)
        decision = {key: result[key] for key in DECISION_FIELDS}
        if decision != case["expected"]:
            raise ValueError(f"Unexpected capacity decision for {name}: {decision!r}.")
        results.append({"case": name, **result})
    return {"result": "PASS", "required_bytes": minimum, "cases": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dashboard", action="store_true", help="Print the self-contained HTML dashboard.")
    args = parser.parse_args()
    try:
        seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
        report = check_fixture(seed)
        if args.dashboard:
            render = runpy.run_path(str(HERE / "dashboard.py"))["render"]
            print(render(report))
        else:
            print(json.dumps(report, indent=2))
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"Resource Capacity replay failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
