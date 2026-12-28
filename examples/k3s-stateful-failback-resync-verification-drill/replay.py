"""Apply a pinned fictional journal tail inside a disposable SQLite database."""

from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "apply_tail_then_retry": (
        [("pass", "tail_applied", 2, 2, None), ("pass", "already_in_sync", 0, 0, None)],
        [(42, "fixture-anchor"), (43, "fixture-update-43"), (44, "fixture-update-44")],
    ),
    "active_checkpoint_advanced": (
        [("hold", "active_checkpoint_changed", 0, 0, None)],
        [(42, "fixture-anchor")],
    ),
    "conflicting_row_rolls_back_tail": (
        [("blocked", "journal_contents_conflict", 0, 1, 44)],
        [(42, "fixture-anchor"), (44, "fixture-conflict-at-44")],
    ),
}


class ResyncConflict(Exception):
    """Abort the SQLite transaction with the first evidence of a conflict."""

    def __init__(self, reason, sequence=None):
        super().__init__(reason)
        self.reason = reason
        self.sequence = sequence


def read_journal(db):
    return db.execute("SELECT sequence, value FROM journal ORDER BY sequence").fetchall()


def resync(db, plan, observed):
    if observed["active"] != plan["active"]:
        return "hold", "active_checkpoint_changed", 0, 0, None
    returning = observed["returning"]
    if returning.get("identity") != plan["returning"] or returning.get("write_fenced") is not True:
        return "hold", "returning_replica_unverified", 0, 0, None

    expected = [tuple(entry) for entry in plan["active"]["journal"]]
    anchor, *tail = expected
    staged = 0
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT value FROM journal WHERE sequence = ?", (anchor[0],)).fetchone() != (anchor[1],):
                raise ResyncConflict("anchor_mismatch", anchor[0])
            for sequence, value in tail:
                row = db.execute("SELECT value FROM journal WHERE sequence = ?", (sequence,)).fetchone()
                if row is None:
                    db.execute("INSERT INTO journal VALUES (?, ?)", (sequence, value))
                    staged += 1
                elif row != (value,):
                    raise ResyncConflict("journal_contents_conflict", sequence)
            if read_journal(db) != expected:
                raise ResyncConflict("unexpected_journal_entries")
    except ResyncConflict as conflict:
        return "blocked", conflict.reason, 0, staged, conflict.sequence

    reason = "tail_applied" if staged else "already_in_sync"
    return "pass", reason, staged, staged, None


def run_case(root, plan, case):
    database = root / "journal.sqlite3"
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("CREATE TABLE journal (sequence INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        db.executemany("INSERT INTO journal VALUES (?, ?)", case["initial_journal"])

    attempts = []
    for _ in range(case["attempts"]):
        with closing(sqlite3.connect(database)) as db:
            attempts.append(resync(db, plan, case["observed"]))

    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as reader:
        if reader.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise SystemExit("Disposable journal integrity check failed")
        entries = read_journal(reader)
    return attempts, entries


def main():
    original = SEED.read_bytes()
    fixture_hash = hashlib.sha256(original).hexdigest()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    temporary_parent = Path(os.environ.get("TMPDIR", "/tmp")).resolve()
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        with TemporaryDirectory(prefix="k3s-failback-resync-", dir=temporary_parent) as directory:
            outcomes[name] = run_case(Path(directory), seed["plan"], case)
        if Path(directory).exists():
            raise SystemExit("Disposable journal cleanup failed")

    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded outcomes: {outcomes}")
    if hashlib.sha256(SEED.read_bytes()).hexdigest() != fixture_hash:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "cases": [
            {
                "case": name,
                "attempts": [
                    {
                        "decision": decision, "reason": reason, "committed_rows": committed,
                        "staged_rows": staged, "issue_sequence": sequence,
                    }
                    for decision, reason, committed, staged, sequence in attempts
                ],
                "final_sequences": [sequence for sequence, _ in entries],
            }
            for name, (attempts, entries) in outcomes.items()
        ],
        "fixture_sha256": fixture_hash,
        "fixture_hash_unchanged": True,
        "cleanup_verified": True,
        "live_restores": 0,
        "live_storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
