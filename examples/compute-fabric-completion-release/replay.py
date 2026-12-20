"""Verify fictional completion evidence and release a held worker slot."""

from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path
import sqlite3
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
SCHEMA = """
CREATE TABLE expected_results (
    job_id TEXT PRIMARY KEY NOT NULL REFERENCES jobs (job_id),
    result_sha256 TEXT NOT NULL
);
CREATE TABLE completions (
    job_id TEXT PRIMARY KEY NOT NULL REFERENCES worker_acceptance (job_id),
    result_sha256 TEXT NOT NULL,
    completed_tick INTEGER NOT NULL
);
CREATE VIEW held_leases AS
    SELECT reservations.lease_id, reservations.job_id, reservations.worker
    FROM reservations LEFT JOIN completions USING (job_id)
    WHERE completions.job_id IS NULL;
CREATE TRIGGER require_free_worker BEFORE INSERT ON reservations
WHEN EXISTS (SELECT 1 FROM held_leases WHERE worker = NEW.worker)
BEGIN
    SELECT RAISE(ABORT, 'worker_lease_held');
END;
"""


def complete(database, receipt, tick):
    job_id = receipt["job_id"]
    actual_digest = sha256(receipt["result_text"].encode("utf-8")).hexdigest()
    with database:
        database.execute("BEGIN IMMEDIATE")
        expected = database.execute("""
            SELECT worker, lease_id, result_sha256, worker_acceptance.recorded_tick
            FROM worker_acceptance JOIN reservations USING (job_id)
            JOIN expected_results USING (job_id)
            WHERE job_id = ? AND outcome = 'accepted'
        """, (job_id,)).fetchone()
        if expected is None:
            return "accepted_job_missing"
        worker, lease, digest, accepted_tick = expected
        if (receipt["worker"], receipt["lease_id"]) != (worker, lease):
            return "lease_mismatch"
        if actual_digest != digest:
            return "result_hash_mismatch"
        recorded = database.execute(
            "SELECT completed_tick FROM completions WHERE job_id = ?", (job_id,)
        ).fetchone()
        if tick < (recorded[0] if recorded is not None else accepted_tick):
            return "stale_completion"
        if recorded is not None:
            return "already_completed"
        database.execute("INSERT INTO completions VALUES (?, ?, ?)", (job_id, digest, tick))
    return "completion_recorded"


def dispatch_next(database, handoff, job_id, observation, assess, tick):
    try:
        return handoff(database, job_id, observation, assess, tick)
    except sqlite3.IntegrityError as error:
        if str(error) != "worker_lease_held":
            raise
        return "worker_lease_held"


def seed_ledger(path, seed, dispatch_seed, dispatch, acknowledgment, observation, assess):
    original_job = dispatch_seed["job_id"]
    clock = seed["clock"]
    original = acknowledgment["seed_dispatch"](path, dispatch, dispatch_seed, observation, assess)
    lease, _, worker, volume = original["leases"][0]
    identity = {"job_id": original_job, "worker": worker, "lease_id": lease}
    with dispatch["connect"](path) as database:
        result = acknowledgment["reconcile"](database, original_job, identity, clock["accept"], seed["ack_timeout"])
        if result != "acceptance_recorded":
            raise SystemExit("FAIL: worker fixture did not accept the initial job")
        database.executescript(SCHEMA)
        with database:
            database.execute(
                "INSERT INTO expected_results VALUES (?, ?)", (original_job, seed["result"]["sha256"])
            )
            database.execute("""
                INSERT INTO jobs VALUES (?, ?, ?, ?, 'queued', 'selected', ?)
            """, (seed["next_job"], worker, volume, clock["accept"], clock["accept"]))
    return {**identity, "result_text": seed["result"]["text"]}


def snapshot(database):
    statements = {
        "jobs": """SELECT jobs.job_id, coalesce(
                       CASE WHEN completions.job_id IS NOT NULL THEN 'completed' END, jobs.state)
                   FROM jobs LEFT JOIN completions USING (job_id) ORDER BY jobs.job_id""",
        "completions": "SELECT job_id, result_sha256, completed_tick FROM completions ORDER BY job_id",
        "held_leases": "SELECT job_id, lease_id FROM held_leases ORDER BY lease_id",
        "reservation_history": "SELECT job_id, lease_id FROM reservations ORDER BY lease_id",
        "dispatches": "SELECT job_id, recorded_tick FROM dispatches ORDER BY job_id",
    }
    return {name: [list(row) for row in database.execute(query)] for name, query in statements.items()}


def replay_case(path, seed, case, dispatch_seed, dispatch, acknowledgment, observation, assess):
    clock = seed["clock"]
    successor = (dispatch["handoff"], seed["next_job"], observation, assess)
    receipt = seed_ledger(path, seed, dispatch_seed, dispatch, acknowledgment, observation, assess)
    connect = dispatch["connect"]
    with connect(path) as database:
        result = {"next_before_completion": dispatch_next(database, *successor, clock["first_attempt"])}
    result["completion_decisions"] = []
    for attempt in case["completion_attempts"]:
        with connect(path) as database:
            decision = complete(database, {**receipt, **attempt["receipt_overrides"]}, attempt["tick"])
        result["completion_decisions"].append(decision)
    with connect(path) as database:
        result["next_after_completion"] = dispatch_next(database, *successor, clock["next_attempt"])
    if case["retry"]:
        with connect(path) as database:
            before_retry = snapshot(database)
            result["retry"] = complete(database, receipt, clock["retry"])
        with connect(path) as database:
            result["retry_unchanged"] = snapshot(database) == before_retry
    with connect(path) as database:
        result["ledger"] = snapshot(database)
    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    acknowledgment = run_path(str(HERE.parent / "compute-fabric-worker-acknowledgment" / "replay.py"))
    handoff = acknowledgment["HANDOFF"]
    dispatch = run_path(str(handoff / "replay.py"))
    dispatch_seed = json.loads((handoff / "seed.json").read_text(encoding="utf-8"))
    capacity_path = dispatch["CAPACITY"]
    capacity = run_path(str(capacity_path / "replay.py"))
    measure = run_path(str(capacity["HEADROOM"]))["measured_available"]
    capacity_seed = json.loads((capacity_path / "seed.json").read_text(encoding="utf-8"))
    observation = capacity_seed["cases"]["eligible_worker"]["sample"]
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))

    def assess(sample):
        return capacity["assess"](sample, capacity_seed["job"]["required_bytes"], measure)

    with TemporaryDirectory(prefix="compute-fabric-completion-") as directory:
        scratch = Path(directory)
        cases = [replay_case(scratch / f"case-{index}.sqlite3", seed, case, dispatch_seed,
                             dispatch, acknowledgment, observation, assess)
                 for index, case in enumerate(seed["cases"], start=1)]
    if scratch.exists():
        raise SystemExit("FAIL: completion ledger scratch directory remains")
    print(json.dumps({"cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
