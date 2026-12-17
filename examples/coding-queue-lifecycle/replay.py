"""Replay admission, budgets, cancellation, and reviewed recovery in SQLite."""

import json
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
REQUESTS = """
CREATE TABLE request_reservations (
    scope_queue_id TEXT NOT NULL REFERENCES queues (queue_id),
    request_id TEXT NOT NULL,
    queue_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    clock_tick INTEGER NOT NULL CHECK (clock_tick >= 0),
    PRIMARY KEY (scope_queue_id, request_id),
    FOREIGN KEY (queue_id, task_id) REFERENCES tasks (queue_id, task_id)
);
"""


def load_example(name):
    return run_path(str(HERE.parent / name / "replay.py"))


def reserve_request(database, queue_id, task_id, request, manifest, approval, request_refusal):
    request_id, tick = request
    if type(tick) is not int or tick < 0:
        raise ValueError("INVALID_CLOCK_TICK")
    original_id = manifest["queue_id"]
    with database:
        database.execute("BEGIN IMMEDIATE")
        states = database.execute("""
            SELECT queues.state, tasks.state
            FROM queues JOIN tasks USING (queue_id)
            JOIN queues AS original
              ON original.queue_id = coalesce(queues.source_queue_id, queues.queue_id)
            WHERE queues.queue_id = ? AND tasks.task_id = ?
              AND original.queue_id = ? AND original.manifest_sha256 = ?
        """, (queue_id, task_id, original_id, approval["manifest_sha256"])).fetchone()
        if states != ("reserved", "reserved"):
            return "NO_ACTIVE_TASK"
        previous = database.execute("""
            SELECT queue_id, task_id FROM request_reservations
            WHERE scope_queue_id = ? AND request_id = ?
        """, (original_id, request_id)).fetchone()
        if previous is not None:
            return "ALREADY_RESERVED" if previous == (queue_id, task_id) else "REQUEST_ID_CONFLICT"
        count = database.execute("""
            SELECT count(*) FROM request_reservations WHERE scope_queue_id = ?
        """, (original_id,)).fetchone()[0]
        limit = manifest["request_limit"]
        # The approved manifest defines one aggregate cap for all tasks.
        refusal = request_refusal((limit, None, manifest["wall_seconds"]), {"queue": count}, tick)
        if refusal:
            return refusal
        database.execute("""
            INSERT INTO request_reservations
                (scope_queue_id, request_id, queue_id, task_id, clock_tick)
            VALUES (?, ?, ?, ?, ?)
        """, (original_id, request_id, queue_id, task_id, tick))
    return "RESERVED"


def recover_queue(database, seed, cancellation, recovery):
    evidence = seed["settlement"]
    queue_id = evidence["queue_id"]
    manifest = seed["follow_on_manifest"]
    approval = seed["follow_on_approval"]
    recover = recovery["recover_unstarted"]
    return {
        "cancelled": cancellation["cancel_queue"](database, queue_id),
        "new_task_after_cancel": cancellation["reserve_next"](database, queue_id, "late-task"),
        "recovery_before_settlement": recover(database, manifest, approval),
        "settlement": cancellation["settle_stop"](database, evidence),
        "recovery_with_original_approval": recover(database, manifest, seed["approval"]),
        "follow_on": recover(database, manifest, approval),
    }


def apply_requests(database, seed, manifest, case, cancellation, recovery, request_refusal):
    queue_id = manifest["queue_id"]
    task_id = manifest["task_ids"][0]
    result = {"first_task": cancellation["reserve_next"](database, queue_id, seed["settlement"]["reservation_id"])}
    results = [reserve_request(database, queue_id, task_id, case["requests"][0],
                               manifest, seed["approval"], request_refusal)]
    if case["recover"]:
        result["recovery"] = recover_queue(database, seed, cancellation, recovery)
        follow_on = seed["follow_on_manifest"]
        queue_id = follow_on["queue_id"]
        task_id = follow_on["task_ids"][0]
        result["follow_on_task"] = cancellation["reserve_next"](database, queue_id, "follow-on-task")
    results.extend(reserve_request(database, queue_id, task_id, request,
                                   manifest, seed["approval"], request_refusal)
                   for request in case["requests"][1:])
    result["requests"] = results
    return result


def snapshot(database, recovery, cancellation):
    queues = database.execute("""
        SELECT queue_id, source_queue_id, manifest_sha256 FROM queues ORDER BY queue_id
    """)
    return {
        "queues": [
            {"queue_id": queue, "source_queue_id": source, "manifest_sha256": digest,
             **recovery["snapshot"](database, queue)}
            for queue, source, digest in queues
        ],
        "task_count": database.execute("SELECT count(*) FROM tasks").fetchone()[0],
        "task_reservations": cancellation["reservation_rows"](database),
        "request_reservations": [list(row) for row in database.execute("""
            SELECT queue_id, task_id, request_id, clock_tick FROM request_reservations
            ORDER BY clock_tick, request_id
        """)],
    }


def replay_case(path, seed, case, pack, admission, recovery, cancellation, request_refusal):
    manifest_bytes = seed["manifest_text"].encode("utf-8")
    source = (seed["source_text"] + case["source_suffix"]).encode("utf-8")
    with recovery["connect"](path) as database:
        database.executescript(recovery["SCHEMA"] + cancellation["RESERVATIONS"] + REQUESTS)
        decision = admission["admit"](database, manifest_bytes, seed["approval"], source, pack, recovery)
        result = {"admission": decision}
        if decision == "ADMITTED":
            result.update(apply_requests(database, seed, json.loads(manifest_bytes), case,
                                         cancellation, recovery, request_refusal))
    with recovery["connect"](path) as database:
        result["ledger"] = snapshot(database, recovery, cancellation)

    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    admission = load_example("coding-queue-manifest-admission")
    recovery = load_example("coding-queue-recovery")
    cancellation = load_example("coding-queue-cancellation")
    request_refusal = load_example("coding-queue-budget-enforcement")["request_refusal"]
    pack = admission["replay_pack"]()
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="coding-queue-lifecycle-") as directory:
        scratch = Path(directory)
        cases = [
            replay_case(scratch / f"ledger-{number}.sqlite3", seed, case, pack,
                        admission, recovery, cancellation, request_refusal)
            for number, case in enumerate(seed["cases"], start=1)
        ]
    if scratch.exists():
        raise SystemExit("FAIL: lifecycle ledger scratch directory remains")
    print(json.dumps({"cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
