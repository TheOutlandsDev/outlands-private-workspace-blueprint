"""Replay scheduled job evidence using only the checked-in fictional receipts."""

import json
from pathlib import Path


SEED_PATH = Path(__file__).with_name("seed.json")


def evaluate(case):
    run = case["run"]
    if not run["job"] or not run["run_id"]:
        return {"status": "hold", "reason": "run_identity_unverified"}
    exit_status = run["exit_status"]
    if run["exit_code"] != "exited" or type(exit_status) is not int:
        return {"status": "hold", "reason": "process_exit_unverified"}

    if exit_status == 0:
        expected_kind = "success"
        outcome = "success"
    elif exit_status == 1:
        expected_kind = "failure_handler"
        outcome = "failure_handled"
    else:
        return {"status": "hold", "reason": "unexpected_exit_status"}

    receipts = [
        receipt for receipt in case["receipts"]
        if receipt["job"] == run["job"] and receipt["run_id"] == run["run_id"]
    ]
    if any(receipt["kind"] != expected_kind for receipt in receipts):
        return {"status": "hold", "reason": "conflicting_receipt"}
    if not any(receipt["state"] == "completed" for receipt in receipts):
        return {"status": "hold", "reason": f"missing_{expected_kind}_receipt"}

    return {"status": outcome, "reason": "matching_receipt_completed"}


def main():
    seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    cases = seed["cases"]
    if len(cases) != 3 or len({case["name"] for case in cases}) != 3:
        raise SystemExit("Expected exactly three distinct seeded cases.")
    observed = {case["name"]: evaluate(case) for case in cases}
    expected = {case["name"]: case["expected"] for case in cases}
    passed = observed == expected
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": observed}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
