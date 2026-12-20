"""Reconcile fictional worker acknowledgments against a disposable dispatch ledger."""

import json
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
HANDOFF = HERE.parent / "compute-fabric-dispatch-handoff"
SCHEMA = """
CREATE TABLE worker_acceptance (
    job_id TEXT PRIMARY KEY NOT NULL REFERENCES dispatches (job_id),
    outcome TEXT NOT NULL CHECK (outcome IN ('accepted', 'unknown')),
    recorded_tick INTEGER NOT NULL
);
"""


def reconcile(database, job_id, acknowledgment, tick, timeout):
    with database:
        database.execute("BEGIN IMMEDIATE")
        dispatched = database.execute("""
            SELECT reservations.worker, reservations.lease_id, dispatches.recorded_tick
            FROM dispatches JOIN reservations USING (job_id) WHERE job_id = ?
        """, (job_id,)).fetchone()
        if dispatched is None:
            return "dispatch_missing"
        worker, lease, dispatch_tick = dispatched
        if acknowledgment is not None and acknowledgment != {
            "job_id": job_id, "worker": worker, "lease_id": lease,
        }:
            return "acknowledgment_mismatch"

        existing = database.execute(
            "SELECT outcome, recorded_tick FROM worker_acceptance WHERE job_id = ?", (job_id,)
        ).fetchone()
        if tick < dispatch_tick or (existing is not None and tick < existing[1]):
            return "stale_observation"
        if existing is not None:
            return "already_accepted" if existing[0] == "accepted" else "acceptance_unknown"

        if tick >= dispatch_tick + timeout:
            outcome, decision = "unknown", "timeout_held"
        elif acknowledgment is not None:
            outcome, decision = "accepted", "acceptance_recorded"
        else:
            return "waiting_for_acknowledgment"
        database.execute("INSERT INTO worker_acceptance VALUES (?, ?, ?)", (job_id, outcome, tick))
    return decision


def acceptance_rows(database):
    return [
        {"job_id": job, "outcome": outcome, "recorded_tick": tick}
        for job, outcome, tick in database.execute(
            "SELECT job_id, outcome, recorded_tick FROM worker_acceptance ORDER BY job_id"
        )
    ]


def seed_dispatch(path, dispatch, seed, observation, assess):
    job_id = seed["job_id"]
    dispatch["seed_job"](path, job_id, assess(observation), seed["clock"]["selection"])
    with dispatch["connect"](path) as database:
        database.executescript(SCHEMA)
        result = dispatch["handoff"](database, job_id, observation, assess, seed["clock"]["handoff"])
        if result != "dispatch_recorded":
            raise SystemExit("FAIL: fixture did not create its initial dispatch")
        return dispatch["snapshot"](database, job_id)


def replay_case(path, dispatch, seed, case, observation, assess):
    job_id = seed["job_id"]
    original = seed_dispatch(path, dispatch, seed, observation, assess)
    decisions = []
    for event in case["events"]:
        with dispatch["connect"](path) as database:
            decisions.append(reconcile(database, job_id, event["acknowledgment"], event["tick"], case["timeout"]))
        with dispatch["connect"](path) as database:
            if dispatch["snapshot"](database, job_id) != original:
                raise SystemExit(f"FAIL: {case['name']} changed the dispatch or reservation")
    with dispatch["connect"](path) as database:
        result = {
            "decisions": decisions,
            "acceptance_rows": acceptance_rows(database),
            "dispatches": original["dispatches"],
            "leases": original["leases"],
        }
    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    dispatch = run_path(str(HANDOFF / "replay.py"))
    dispatch_seed = json.loads((HANDOFF / "seed.json").read_text(encoding="utf-8"))
    capacity = run_path(str(dispatch["CAPACITY"] / "replay.py"))
    measure = run_path(str(capacity["HEADROOM"]))["measured_available"]
    capacity_seed = json.loads((dispatch["CAPACITY"] / "seed.json").read_text(encoding="utf-8"))
    observation = capacity_seed["cases"]["eligible_worker"]["sample"]
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))

    def assess(sample):
        return capacity["assess"](sample, capacity_seed["job"]["required_bytes"], measure)

    with TemporaryDirectory(prefix="compute-fabric-acknowledgment-") as directory:
        scratch = Path(directory)
        cases = [replay_case(scratch / f"case-{index}.sqlite3", dispatch, dispatch_seed, case, observation, assess)
                 for index, case in enumerate(seed["cases"], start=1)]
    if scratch.exists():
        raise SystemExit("FAIL: acknowledgment ledger scratch directory remains")
    print(json.dumps({"cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
