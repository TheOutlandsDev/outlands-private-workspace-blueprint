"""Replay backup freshness and restore evidence using only checked-in receipts."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re


SEED_PATH = Path(__file__).with_name("seed.json")


def utc_timestamp(value):
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def evaluate(case, as_of, max_age):
    candidates = []
    for receipt in case["backup_receipts"]:
        size = receipt["bytes"]
        digest = receipt["sha256"]
        if (
            receipt["service"] != case["service"]
            or receipt["status"] != "success"
            or type(size) is not int
            or size <= 0
            or not receipt["backup_id"]
            or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
        ):
            continue
        captured_at = utc_timestamp(receipt["captured_at"])
        if captured_at <= as_of:
            candidates.append((captured_at, receipt))

    candidates.sort(key=lambda entry: entry[0], reverse=True)
    if not candidates or (len(candidates) > 1 and candidates[0][0] == candidates[1][0]):
        return {"status": "backup_unverified", "backup_id": None, "age_seconds": None}

    captured_at, backup = candidates[0]
    age = as_of - captured_at
    if age > max_age:
        status = "stale"
    elif any(
        restore["status"] == "pass"
        and restore["service"] == backup["service"]
        and restore["backup_id"] == backup["backup_id"]
        and restore["sha256"] == backup["sha256"]
        and captured_at <= utc_timestamp(restore["completed_at"]) <= as_of
        for restore in case["restore_receipts"]
    ):
        status = "ready"
    else:
        status = "restore_unverified"

    return {
        "status": status,
        "backup_id": backup["backup_id"],
        "age_seconds": int(age.total_seconds()),
    }


def main():
    seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    as_of = utc_timestamp(seed["as_of"])
    max_age = timedelta(hours=seed["max_age_hours"])
    cases = seed["cases"]
    if len(cases) != 3 or len({case["name"] for case in cases}) != 3:
        raise SystemExit("Expected exactly three distinct seeded cases.")
    observed = {case["name"]: evaluate(case, as_of, max_age) for case in cases}
    expected = {case["name"]: case["expected"] for case in cases}
    passed = observed == expected
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": observed}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
