"""Replay fictional queue reservation and recovery with a disposable ledger."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


SCHEMA = """
CREATE TABLE queues (
    queue_id TEXT PRIMARY KEY NOT NULL,
    source_queue_id TEXT UNIQUE REFERENCES queues (queue_id),
    manifest_sha256 TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('reserved', 'held'))
);
CREATE TABLE tasks (
    queue_id TEXT NOT NULL REFERENCES queues (queue_id),
    position INTEGER NOT NULL,
    task_id TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('unstarted', 'reserved', 'completed', 'failed', 'uncertain')),
    PRIMARY KEY (queue_id, task_id),
    UNIQUE (queue_id, position)
);
"""


def connect(path):
    database = sqlite3.connect(path)
    database.execute("PRAGMA foreign_keys = ON")
    return closing(database)


def manifest_digest(manifest):
    data = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(data).hexdigest()


def insert_queue(database, manifest, state="reserved"):
    queue_id = manifest["queue_id"]
    inserted = database.execute("""
        INSERT INTO queues (queue_id, source_queue_id, manifest_sha256, state)
        VALUES (?, ?, ?, ?)
        ON CONFLICT (queue_id) DO NOTHING
    """, (queue_id, manifest.get("source_queue_id"), manifest_digest(manifest), state))
    if inserted.rowcount != 1:
        return False
    database.executemany("""
        INSERT INTO tasks (queue_id, position, task_id, state)
        VALUES (?, ?, ?, 'unstarted')
    """, [(queue_id, position, task_id) for position, task_id in enumerate(manifest["task_ids"])])
    return True


def initial_manifest(original):
    return {"queue_id": original["queue_id"], "task_ids": [task_id for task_id, _ in original["tasks"]]}


def seed_ledger(path, original):
    with connect(path) as database:
        database.executescript(SCHEMA)
        with database:
            insert_queue(database, initial_manifest(original), original["state"])
            database.executemany("""
                UPDATE tasks SET state = ? WHERE queue_id = ? AND task_id = ?
            """, [(state, original["queue_id"], task_id) for task_id, state in original["tasks"]])


def snapshot(database, queue_id):
    state = database.execute("SELECT state FROM queues WHERE queue_id = ?", (queue_id,)).fetchone()
    tasks = database.execute("""
        SELECT task_id, state FROM tasks WHERE queue_id = ? ORDER BY position
    """, (queue_id,))
    return {"state": state[0], "tasks": [list(row) for row in tasks]}


def hold_interrupted(database, queue_id):
    with database:
        interrupted = database.execute("""
            UPDATE tasks SET state = 'uncertain' WHERE queue_id = ? AND state = 'reserved'
        """, (queue_id,))
        if interrupted.rowcount:
            database.execute("UPDATE queues SET state = 'held' WHERE queue_id = ?", (queue_id,))
    return interrupted.rowcount


def recover_unstarted(database, manifest, approval):
    if approval["decision"] != "approve" or approval["manifest_sha256"] != manifest_digest(manifest):
        return "RECOVERY_APPROVAL_MISMATCH"

    source_id = manifest["source_queue_id"]
    with database:
        database.execute("BEGIN IMMEDIATE")
        source = database.execute("SELECT state FROM queues WHERE queue_id = ?", (source_id,)).fetchone()
        if source is None or source[0] != "held":
            return "SOURCE_NOT_HELD"
        states = snapshot(database, source_id)["tasks"]
        if any(state == "reserved" for _, state in states):
            return "SOURCE_HAS_UNRECONCILED_TASKS"
        unstarted = [task_id for task_id, state in states if state == "unstarted"]
        if not unstarted or manifest["task_ids"] != unstarted:
            return "RECOVERY_SCOPE_MISMATCH"
        existing = database.execute("SELECT 1 FROM queues WHERE source_queue_id = ?", (source_id,))
        if existing.fetchone() is not None:
            return "RECOVERY_ALREADY_RESERVED"
        if not insert_queue(database, manifest):
            return "QUEUE_ID_ALREADY_RESERVED"
    return "RECOVERY_RESERVED"


def replay_case(case, path):
    original = case["original"]
    original_id = original["queue_id"]
    seed_ledger(path, original)
    with connect(path) as database:
        before = snapshot(database, original_id)
        if case["name"] == "duplicate-submission":
            with database:
                inserted = insert_queue(database, initial_manifest(original))
            result = {"decision": "RESERVED" if inserted else "QUEUE_ID_ALREADY_RESERVED"}
        elif case["name"] == "uncertain-outcome":
            count = hold_interrupted(database, original_id)
            result = {"decision": "UNCERTAIN_OUTCOME" if count else "NO_INTERRUPTED_TASK",
                      "uncertain_tasks": count}
        elif case["name"] == "partial-recovery":
            manifest = case["recovery_manifest"]
            result = {"decision": recover_unstarted(database, manifest, case["review"])}
        else:
            raise SystemExit("FAIL: unknown queue recovery case")

    with connect(path) as database:
        if result["decision"] == "RECOVERY_RESERVED":
            result["recovery"] = snapshot(database, case["recovery_manifest"]["queue_id"])
        result["original"] = snapshot(database, original_id)
        result["original_unchanged"] = result["original"] == before
        result["queue_reservations"] = database.execute("SELECT count(*) FROM queues").fetchone()[0]
    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    seed = json.loads(Path(__file__).with_name("seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="coding-queue-recovery-") as directory:
        scratch = Path(directory)
        cases = [
            replay_case(case, scratch / f"ledger-{number}.sqlite3")
            for number, case in enumerate(seed["cases"], start=1)
        ]
    if scratch.exists():
        raise SystemExit("FAIL: queue ledger scratch directory remains")
    print(json.dumps({"cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
