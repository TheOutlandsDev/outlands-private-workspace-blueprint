"""Replay a fictional dispatch handoff with SQLite and a seeded clock."""

from contextlib import closing
import json
from pathlib import Path
from runpy import run_path
import sqlite3
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
CAPACITY = HERE.parent / "resource-capacity-replay"
SCHEMA = """
CREATE TABLE jobs (
    job_id TEXT PRIMARY KEY NOT NULL,
    worker TEXT NOT NULL,
    target_filesystem TEXT NOT NULL,
    selected_tick INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('queued', 'dispatched')),
    reason TEXT NOT NULL,
    decision_tick INTEGER NOT NULL
);
CREATE TABLE reservations (
    lease_id TEXT PRIMARY KEY NOT NULL,
    job_id TEXT UNIQUE REFERENCES jobs (job_id),
    worker TEXT NOT NULL,
    target_filesystem TEXT NOT NULL
);
CREATE TABLE dispatches (
    job_id TEXT PRIMARY KEY NOT NULL REFERENCES reservations (job_id),
    recorded_tick INTEGER NOT NULL
);
"""


def connect(path):
    database = sqlite3.connect(path)
    database.execute("PRAGMA foreign_keys = ON")
    return closing(database)


def seed_job(path, job_id, selected, tick):
    worker = selected["worker"]
    target = selected["target_filesystem"]
    with connect(path) as database:
        database.executescript(SCHEMA)
        with database:
            database.execute(
                "INSERT INTO jobs VALUES (?, ?, ?, ?, 'queued', 'selected', ?)",
                (job_id, worker, target, tick, tick),
            )
            existing = selected["existing_lease"]
            if existing is not None:
                database.execute(
                    "INSERT INTO reservations VALUES (?, NULL, ?, ?)", (existing, worker, target)
                )


def handoff(database, job_id, observation, assess, tick):
    with database:
        database.execute("BEGIN IMMEDIATE")
        selected = database.execute("""
            SELECT worker, target_filesystem, state, decision_tick FROM jobs WHERE job_id = ?
        """, (job_id,)).fetchone()
        if selected is None:
            return "unknown_job"
        worker, target, state, last_tick = selected
        if state == "dispatched":
            return "already_dispatched"
        if tick <= last_tick:
            return "stale_observation"
        if (observation["worker"], observation["target_filesystem"]) != (worker, target):
            return "selection_mismatch"

        decision = assess(observation)
        if decision["decision"] != "eligible":
            database.execute(
                "UPDATE jobs SET reason = ?, decision_tick = ? WHERE job_id = ?",
                (decision["reason"], tick, job_id),
            )
            return "held"

        database.execute(
            "INSERT INTO reservations VALUES (?, ?, ?, ?)",
            (f"lease-{job_id}", job_id, worker, target),
        )
        database.execute("INSERT INTO dispatches VALUES (?, ?)", (job_id, tick))
        database.execute("""
            UPDATE jobs SET state = 'dispatched', reason = ?, decision_tick = ? WHERE job_id = ?
        """, (decision["reason"], tick, job_id))
    return "dispatch_recorded"


def snapshot(database, job_id):
    state, reason, tick = database.execute("""
        SELECT state, reason, decision_tick FROM jobs WHERE job_id = ?
    """, (job_id,)).fetchone()
    return {
        "job": {"state": state, "reason": reason, "decision_tick": tick},
        "leases": [list(row) for row in database.execute("""
            SELECT lease_id, job_id, worker, target_filesystem FROM reservations ORDER BY lease_id
        """)],
        "dispatches": [list(row) for row in database.execute("""
            SELECT job_id, recorded_tick FROM dispatches ORDER BY job_id
        """)],
    }


def replay_case(path, seed, case, capacity_cases, assess):
    job_id = seed["job_id"]
    clock = seed["clock"]
    observation = capacity_cases[case["capacity_case"]]["sample"]
    selected = {**observation, **case["selection_snapshot"]}
    selection = assess(selected)
    if selection["decision"] != "eligible":
        raise SystemExit(f"FAIL: {case['name']} did not select an eligible worker")
    seed_job(path, job_id, selection, clock["selection"])
    with connect(path) as database:
        prior = snapshot(database, job_id)
        outcome = handoff(database, job_id, observation, assess, clock["handoff"])
    with connect(path) as database:
        stored = snapshot(database, job_id)
        result = {
            "selection": selection["reason"],
            "handoff": outcome,
            "existing_leases_preserved": set(map(tuple, prior["leases"])) <= set(map(tuple, stored["leases"])),
            "ledger": stored,
        }
        if case["retry"]:
            result["retry"] = handoff(database, job_id, observation, assess, clock["retry"])
    if case["retry"]:
        with connect(path) as database:
            result["retry_unchanged"] = snapshot(database, job_id) == stored
    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    capacity = run_path(str(CAPACITY / "replay.py"))
    headroom = run_path(str(capacity["HEADROOM"]))
    capacity_seed = json.loads((CAPACITY / "seed.json").read_text(encoding="utf-8"))
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))

    def assess(observation):
        return capacity["assess"](
            observation, capacity_seed["job"]["required_bytes"], headroom["measured_available"]
        )

    with TemporaryDirectory(prefix="compute-fabric-dispatch-") as directory:
        scratch = Path(directory)
        cases = [replay_case(scratch / f"case-{index}.sqlite3", seed, case, capacity_seed["cases"], assess)
                 for index, case in enumerate(seed["cases"], start=1)]
    if scratch.exists():
        raise SystemExit("FAIL: dispatch ledger scratch directory remains")
    print(json.dumps({"cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
