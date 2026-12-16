"""Bind fictional evaluation receipts to a separately supplied run context."""

from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3


TOKEN = re.compile(r"[a-z0-9][a-z0-9.-]{0,63}")
BINDING_FIELDS = {
    "job_id": TOKEN,
    "attempt_id": TOKEN,
    "candidate_sha256": re.compile(r"[a-f0-9]{64}"),
    "evaluation_version": TOKEN,
}


def valid_binding(record):
    return all(
        isinstance(record[field], str) and pattern.fullmatch(record[field])
        for field, pattern in BINDING_FIELDS.items()
    )


def rejection_reason(context, receipt):
    if (not isinstance(context, dict) or context.keys() != BINDING_FIELDS.keys()
            or not valid_binding(context)):
        return "INVALID_EXPECTED_CONTEXT"
    if (not isinstance(receipt, dict) or receipt.keys() != BINDING_FIELDS.keys() | {"result"}
            or not valid_binding(receipt) or receipt["result"] not in ("pass", "fail")):
        return "INVALID_RECEIPT"
    for field in BINDING_FIELDS:
        if receipt[field] != context[field]:
            return f"{field.upper()}_MISMATCH"
    if receipt["result"] != "pass":
        return "EVALUATION_DID_NOT_PASS"
    return None


def create_table(database):
    database.execute("""
        CREATE TABLE acceptance (
            job_id TEXT NOT NULL,
            attempt_id TEXT NOT NULL,
            candidate_sha256 TEXT NOT NULL,
            evaluation_version TEXT NOT NULL,
            PRIMARY KEY (job_id, attempt_id)
        )
    """)


def record_receipt(database, context, receipt):
    reason = rejection_reason(context, receipt)
    if reason is not None:
        return {"status": "rejected", "reason": reason}

    with database:
        database.execute("""
            INSERT INTO acceptance (job_id, attempt_id, candidate_sha256, evaluation_version)
            VALUES (:job_id, :attempt_id, :candidate_sha256, :evaluation_version)
        """, context)
    return {"status": "accepted"}


def run_case(context, case):
    with closing(sqlite3.connect(":memory:")) as database:
        database.row_factory = sqlite3.Row
        create_table(database)
        result = record_receipt(database, context, case["receipt"])
        accepted = [dict(row) for row in database.execute("SELECT * FROM acceptance")]
    expected_rows = [context] if case["expected"]["status"] == "accepted" else []
    if result != case["expected"] or accepted != expected_rows:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result, "acceptance_records": len(accepted)}


def main():
    fixture = Path(__file__).with_name("seed.json")
    seed = json.loads(fixture.read_text(encoding="utf-8"))
    cases = [run_case(seed["expected_context"], case) for case in seed["cases"]]
    print(json.dumps({"cases": cases}, indent=2))


if __name__ == "__main__":
    main()
