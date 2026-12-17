"""Replay fictional cancellation and settlement in a disposable SQLite ledger."""

import json
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
RECOVERY = HERE.parent / "coding-queue-recovery" / "replay.py"
RESERVATIONS = """
CREATE TABLE reservations (
    reservation_id TEXT PRIMARY KEY NOT NULL,
    queue_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    stop_confirmed INTEGER NOT NULL DEFAULT 0 CHECK (stop_confirmed IN (0, 1)),
    UNIQUE (queue_id, task_id),
    FOREIGN KEY (queue_id, task_id) REFERENCES tasks (queue_id, task_id)
);
"""


def reserve_next(database, queue_id, reservation_id):
    with database:
        database.execute("BEGIN IMMEDIATE")
        queue = database.execute("SELECT state FROM queues WHERE queue_id = ?", (queue_id,)).fetchone()
        if queue is None:
            return "UNKNOWN_QUEUE"
        if queue[0] != "reserved":
            return "QUEUE_HELD"
        active = database.execute("""
            SELECT 1 FROM tasks WHERE queue_id = ? AND state = 'reserved'
        """, (queue_id,)).fetchone()
        if active is not None:
            return "RESERVATION_IN_FLIGHT"
        task = database.execute("""
            SELECT task_id FROM tasks WHERE queue_id = ? AND state = 'unstarted'
            ORDER BY position LIMIT 1
        """, (queue_id,)).fetchone()
        if task is None:
            return "NO_UNSTARTED_TASK"

        task_id = task[0]
        reservation = database.execute("""
            INSERT INTO reservations (reservation_id, queue_id, task_id) VALUES (?, ?, ?)
            ON CONFLICT (reservation_id) DO NOTHING
        """, (reservation_id, queue_id, task_id))
        if reservation.rowcount != 1:
            return "RESERVATION_ID_ALREADY_USED"
        database.execute("""
            UPDATE tasks SET state = 'reserved' WHERE queue_id = ? AND task_id = ?
        """, (queue_id, task_id))
    return "TASK_RESERVED"


def cancel_queue(database, queue_id):
    with database:
        changed = database.execute("""
            UPDATE queues SET state = 'held' WHERE queue_id = ? AND state = 'reserved'
        """, (queue_id,))
    return "CANCEL_RECORDED" if changed.rowcount else "NO_ACTIVE_QUEUE"


def settle_stop(database, evidence):
    if evidence["outcome"] != "stopped":
        return "SETTLEMENT_MISMATCH"
    reservation_id, queue_id, task_id = (
        evidence["reservation_id"], evidence["queue_id"], evidence["task_id"],
    )
    with database:
        database.execute("BEGIN IMMEDIATE")
        existing = database.execute("""
            SELECT queues.state, tasks.state, reservations.stop_confirmed
            FROM reservations JOIN queues USING (queue_id) JOIN tasks USING (queue_id, task_id)
            WHERE reservation_id = ? AND queue_id = ? AND task_id = ?
        """, (reservation_id, queue_id, task_id)).fetchone()
        if existing != ("held", "reserved", 0):
            return "SETTLEMENT_MISMATCH"

        database.execute("UPDATE reservations SET stop_confirmed = 1 WHERE reservation_id = ?", (reservation_id,))
        database.execute("""
            UPDATE tasks SET state = 'uncertain' WHERE queue_id = ? AND task_id = ?
        """, (queue_id, task_id))
    return "STOP_CONFIRMED"


def reservation_rows(database):
    return [
        {"reservation_id": reservation, "task_id": task, "stop_confirmed": bool(stopped)}
        for reservation, task, stopped in database.execute("""
            SELECT reservation_id, task_id, stop_confirmed FROM reservations ORDER BY reservation_id
        """)
    ]


def replay_case(seed, case, path, recovery):
    original = seed["original"]
    queue_id = original["queue_id"]
    recovery["seed_ledger"](path, original)
    with recovery["connect"](path) as database:
        database.executescript(RESERVATIONS)
        if case["reserve_before_cancel"]:
            if reserve_next(database, queue_id, seed["first_reservation_id"]) != "TASK_RESERVED":
                raise SystemExit("FAIL: initial fictional task was not reserved")
        decision = cancel_queue(database, queue_id)

    with recovery["connect"](path) as database:
        after_cancel = reserve_next(database, queue_id, seed["late_reservation_id"])
        result = {"cancellation": decision, "after_cancel": after_cancel}
        if case["settle"]:
            manifest = seed["recovery_manifest"]
            approval = seed["review"]
            recover = recovery["recover_unstarted"]
            result["recovery_before_settlement"] = recover(database, manifest, approval)
            result["wrong_settlement"] = settle_stop(database, seed["wrong_settlement"])
            result["recovery_after_wrong_settlement"] = recover(database, manifest, approval)
            result["matching_settlement"] = settle_stop(database, seed["matching_settlement"])
            result["recovery_after_settlement"] = recover(database, manifest, approval)

    with recovery["connect"](path) as database:
        if result.get("recovery_after_settlement") == "RECOVERY_RESERVED":
            result["follow_on"] = recovery["snapshot"](database, seed["recovery_manifest"]["queue_id"])
        result["original"] = recovery["snapshot"](database, queue_id)
        result["task_reservations"] = reservation_rows(database)
        result["queue_count"] = database.execute("SELECT count(*) FROM queues").fetchone()[0]
    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    recovery = run_path(str(RECOVERY))
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="coding-queue-cancellation-") as directory:
        scratch = Path(directory)
        cases = [
            replay_case(seed, case, scratch / f"ledger-{index}.sqlite3", recovery)
            for index, case in enumerate(seed["cases"], start=1)
        ]
    if scratch.exists():
        raise SystemExit("FAIL: cancellation ledger scratch directory remains")
    print(json.dumps({"cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
