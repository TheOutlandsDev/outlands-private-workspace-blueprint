"""Check fictional queue request budgets and a seeded deadline in SQLite."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


SCHEMA = """
CREATE TABLE queues (
    queue_id TEXT PRIMARY KEY NOT NULL,
    request_limit INTEGER NOT NULL CHECK (request_limit > 0),
    deadline_tick INTEGER NOT NULL CHECK (deadline_tick >= 0)
);
CREATE TABLE tasks (
    queue_id TEXT NOT NULL REFERENCES queues (queue_id),
    task_id TEXT NOT NULL,
    request_limit INTEGER NOT NULL CHECK (request_limit > 0),
    PRIMARY KEY (queue_id, task_id)
);
CREATE TABLE reservations (
    queue_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    clock_tick INTEGER NOT NULL CHECK (clock_tick >= 0),
    PRIMARY KEY (queue_id, request_id),
    FOREIGN KEY (queue_id, task_id) REFERENCES tasks (queue_id, task_id)
);
"""


def connect(path):
    database = sqlite3.connect(path)
    database.execute("PRAGMA foreign_keys = ON")
    return closing(database)


def counts(database, queue_id, task_id):
    queue_used, task_used = database.execute("""
        SELECT count(*), count(CASE WHEN task_id = ? THEN 1 END)
        FROM reservations WHERE queue_id = ?
    """, (task_id, queue_id)).fetchone()
    return {"queue": queue_used, "task": task_used}


def request_refusal(limits, used, clock_tick):
    queue_limit, task_limit, deadline = limits
    if clock_tick >= deadline:
        return "DEADLINE_REACHED"
    if used["queue"] >= queue_limit:
        return "QUEUE_BUDGET_EXHAUSTED"
    if task_limit is not None and used["task"] >= task_limit:
        return "TASK_BUDGET_EXHAUSTED"
    return None


def reserve_request(database, queue_id, task_id, request_id, clock_tick):
    if type(clock_tick) is not int or clock_tick < 0:
        raise ValueError("INVALID_CLOCK_TICK")
    with database:
        database.execute("BEGIN IMMEDIATE")
        limits = database.execute("""
            SELECT queues.request_limit, tasks.request_limit, queues.deadline_tick
            FROM queues JOIN tasks USING (queue_id)
            WHERE queue_id = ? AND task_id = ?
        """, (queue_id, task_id)).fetchone()
        if limits is None:
            return "UNKNOWN_TASK"
        existing = database.execute("""
            SELECT task_id FROM reservations WHERE queue_id = ? AND request_id = ?
        """, (queue_id, request_id)).fetchone()
        if existing is not None:
            return "ALREADY_RESERVED" if existing[0] == task_id else "REQUEST_ID_CONFLICT"

        refusal = request_refusal(limits, counts(database, queue_id, task_id), clock_tick)
        if refusal:
            return refusal
        database.execute("""
            INSERT INTO reservations (queue_id, request_id, task_id, clock_tick)
            VALUES (?, ?, ?, ?)
        """, (queue_id, request_id, task_id, clock_tick))
    return "RESERVED"


def seed_ledger(path, seed, history_size):
    queue = seed["queue"]
    queue_id = queue["queue_id"]
    with connect(path) as database:
        database.executescript(SCHEMA)
        with database:
            database.execute("""
                INSERT INTO queues (queue_id, request_limit, deadline_tick) VALUES (?, ?, ?)
            """, (queue_id, queue["request_limit"], queue["deadline_tick"]))
            database.executemany("""
                INSERT INTO tasks (queue_id, task_id, request_limit) VALUES (?, ?, ?)
            """, [(queue_id, task_id, limit) for task_id, limit in seed["task_limits"].items()])
            database.executemany("""
                INSERT INTO reservations (queue_id, request_id, task_id, clock_tick)
                VALUES (?, ?, ?, ?)
            """, [(queue_id, *row) for row in seed["reservation_history"][:history_size]])


def reservation_rows(database, queue_id):
    return set(database.execute("""
        SELECT request_id, task_id, clock_tick FROM reservations WHERE queue_id = ?
    """, (queue_id,)))


def replay_case(seed, case, path):
    queue_id = seed["queue"]["queue_id"]
    task_id = seed["request"]["task_id"]
    request_id = seed["request"]["request_id"]
    tick = case["clock_tick"]
    seed_ledger(path, seed, case["history_size"])
    with connect(path) as database:
        before = counts(database, queue_id, task_id)
        prior_rows = reservation_rows(database, queue_id)
        decision = reserve_request(database, queue_id, task_id, request_id, tick)
    with connect(path) as database:
        after = counts(database, queue_id, task_id)
        current_rows = reservation_rows(database, queue_id)

    expected_new = {(request_id, task_id, tick)} if decision == "RESERVED" else set()
    if current_rows != prior_rows | expected_new:
        raise SystemExit(f"FAIL: unexpected reservation ledger change in {case['name']}")
    result = {
        "decision": decision, "clock_tick": tick, "before": before, "after": after,
        "reservation_written": bool(current_rows - prior_rows),
    }
    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    seed = json.loads(Path(__file__).with_name("seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="coding-queue-budget-") as directory:
        scratch = Path(directory)
        cases = [
            replay_case(seed, case, scratch / f"ledger-{index}.sqlite3")
            for index, case in enumerate(seed["cases"], start=1)
        ]
    if scratch.exists():
        raise SystemExit("FAIL: budget ledger scratch directory remains")
    print(json.dumps({"cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
