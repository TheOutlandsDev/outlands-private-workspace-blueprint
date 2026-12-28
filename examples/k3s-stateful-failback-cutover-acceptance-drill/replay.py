"""Verify a fictional stateful failback and first write in disposable SQLite."""

from contextlib import closing
import hashlib
import json
from os import environ
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "fenced_then_write": ("pass", "first_write_verified", 1, 45),
    "outgoing_still_writing": ("blocked", "outgoing_writer_not_fenced", 0, 44),
    "checkpoint_advanced": ("hold", "checkpoint_advanced", 0, 44),
}


def journal(db):
    return db.execute("SELECT sequence, value FROM journal ORDER BY sequence").fetchall()


def writer(db):
    return db.execute("SELECT worker, volume, generation FROM writer").fetchone()


def assess(plan, evidence):
    if (
        evidence["handoff"] != plan["handoff"]
        or evidence["controller"] != plan["controller"]
        or evidence["outgoing"] != plan["outgoing"]
        or evidence["returning"] != plan["returning"]
    ):
        return "hold", "observation_identity_mismatch"
    if not plan["resynced_at"] <= evidence["observed_at"] <= plan["reviewed_at"]:
        return "hold", "observation_outside_review_window"
    if evidence["returning_fenced"] is not True:
        return "blocked", "returning_writer_not_fenced"
    if evidence["outgoing_fenced"] is not True:
        return "blocked", "outgoing_writer_not_fenced"
    fenced_at = evidence["outgoing_fenced_at"]
    if fenced_at is None or not plan["resynced_at"] <= fenced_at <= evidence["observed_at"]:
        return "hold", "fence_order_unverified"
    if evidence["checkpoint"] != plan["synced_journal"][-1][0]:
        return "hold", "checkpoint_advanced"
    return "ready", "handoff_evidence_verified"


def append_if_writer(db, identity, entry):
    cursor = db.execute(
        """INSERT INTO journal (sequence, value)
           SELECT ?, ? FROM writer WHERE worker = ? AND volume = ? AND generation = ?""",
        (*entry, *identity),
    )
    return cursor.rowcount


def run_case(path, plan, evidence):
    synced = [tuple(row) for row in plan["synced_journal"]]
    outgoing = tuple(plan["outgoing"])
    incoming = tuple(plan["returning"])
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE journal (sequence INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        db.execute("""CREATE TABLE writer (
            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
            worker TEXT NOT NULL, volume TEXT NOT NULL, generation INTEGER NOT NULL
        )""")
        db.executemany("INSERT INTO journal VALUES (?, ?)", synced)
        db.execute("INSERT INTO writer VALUES (1, ?, ?, ?)", outgoing)

    before = path.read_bytes()
    decision, reason = assess(plan, evidence)
    committed = 0
    expected_rows = synced
    expected_writer = outgoing
    if decision == "ready":
        if incoming[0] == outgoing[0] or incoming[2] != outgoing[2] + 1:
            raise SystemExit("Invalid seeded writer transition")
        first = (synced[-1][0] + 1, plan["first_value"])
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if writer(db) != outgoing or journal(db) != synced:
                raise SystemExit("Disposable state changed before handoff")
            db.execute("UPDATE writer SET worker = ?, volume = ?, generation = ?", incoming)
            if append_if_writer(db, outgoing, (first[0], "fixture-old-writer-attempt")) != 0:
                raise SystemExit("Outgoing writer was able to append")
            if append_if_writer(db, (incoming[0], outgoing[1], incoming[2]), first) != 0:
                raise SystemExit("A write for the wrong volume was accepted")
            committed = append_if_writer(db, incoming, first)
            if committed != 1:
                raise SystemExit("Returning writer did not append exactly one row")
        expected_rows = [*synced, first]
        expected_writer = incoming

    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as reader:
        if reader.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise SystemExit("Disposable database integrity check failed")
        if writer(reader) != expected_writer or journal(reader) != expected_rows:
            raise SystemExit("Readback did not match the expected writer and journal")
    if decision == "ready":
        decision, reason = "pass", "first_write_verified"
    elif path.read_bytes() != before:
        raise SystemExit("A rejected handoff changed the disposable database")
    return decision, reason, committed, expected_rows[-1][0]


def main():
    original = SEED.read_bytes()
    seed = json.loads(original)
    outcomes = {}
    temporary_parent = Path(environ.get("TMPDIR", "/tmp")).resolve()
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        with TemporaryDirectory(prefix="k3s-failback-cutover-", dir=temporary_parent) as directory:
            outcomes[name] = run_case(Path(directory) / "journal.sqlite3", seed["plan"], case)
        if Path(directory).exists():
            raise SystemExit("Disposable database cleanup failed")
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded outcomes: {outcomes}")
    if SEED.read_bytes() != original:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "cases": [
            {
                "case": name,
                "decision": decision,
                "reason": reason,
                "committed_rows": committed,
                "final_sequence": sequence,
            }
            for name, (decision, reason, committed, sequence) in outcomes.items()
        ],
        "fixture_sha256": hashlib.sha256(original).hexdigest(),
        "fixture_hash_unchanged": True,
        "cleanup_verified": True,
        "live_cutovers": 0,
        "live_restores": 0,
        "live_storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
