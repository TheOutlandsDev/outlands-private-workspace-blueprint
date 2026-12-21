"""Build three fictional Compute Pool snapshots and render the read-only dashboard."""

import argparse
from html import escape
import json
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
LABELS = {
    "pending": "Awaiting acknowledgment",
    "timeout": "Acknowledgment timed out",
    "reassigned": "Completed and reassigned",
}
ACCEPTANCE = {
    "pending": "Awaiting acknowledgment",
    "unknown": "Acceptance unknown · lease held",
    "accepted": "Accepted",
}


def load_seed(directory):
    return json.loads((directory / "seed.json").read_text(encoding="utf-8"))


def project(database, worker):
    lease = database.execute("""
        SELECT held_leases.job_id, held_leases.lease_id,
               coalesce(worker_acceptance.outcome, 'pending')
        FROM held_leases LEFT JOIN worker_acceptance USING (job_id)
        WHERE held_leases.worker = ?
    """, (worker,)).fetchall()
    if len(lease) > 1:
        raise ValueError("Fictional worker has more than one active lease")
    queued = database.execute("""
        SELECT job_id FROM jobs WHERE worker = ? AND state = 'queued'
        ORDER BY selected_tick, job_id
    """, (worker,))
    completed = database.execute("""
        SELECT completions.job_id, completed_tick
        FROM completions JOIN jobs USING (job_id) WHERE worker = ?
        ORDER BY completed_tick, job_id
    """, (worker,))
    return {
        "worker": worker,
        "available_slots": 1 - len(lease),
        "active": [dict(zip(("job", "lease", "acceptance"), row)) for row in lease],
        "queued": [row[0] for row in queued],
        "completed": [{"job": job, "tick": tick} for job, tick in completed],
    }


def seed_pending(path, completion_seed, dispatch, ack, completion, observation, assess, dispatch_seed):
    ack["seed_dispatch"](path, dispatch, dispatch_seed, observation, assess)
    with dispatch["connect"](path) as database:
        database.executescript(completion["SCHEMA"])
        with database:
            tick = dispatch_seed["clock"]["handoff"]
            database.execute("""
                INSERT INTO jobs VALUES (?, ?, ?, ?, 'queued', 'selected', ?)
            """, (completion_seed["next_job"], observation["worker"], observation["target_filesystem"], tick, tick))


def replay(seed):
    ack = run_path(str(HERE.parent / "compute-fabric-worker-acknowledgment" / "replay.py"))
    dispatch = run_path(str(ack["HANDOFF"] / "replay.py"))
    dispatch_seed = load_seed(ack["HANDOFF"])
    completion_path = HERE.parent / "compute-fabric-completion-release"
    completion = run_path(str(completion_path / "replay.py"))
    completion_seed = load_seed(completion_path)
    capacity = run_path(str(dispatch["CAPACITY"] / "replay.py"))
    measure = run_path(str(capacity["HEADROOM"]))["measured_available"]
    capacity_seed = load_seed(dispatch["CAPACITY"])
    observation = capacity_seed["cases"]["eligible_worker"]["sample"]
    worker = observation["worker"]

    def assess(sample):
        return capacity["assess"](sample, capacity_seed["job"]["required_bytes"], measure)

    with TemporaryDirectory(prefix="compute-pool-dashboard-") as directory:
        scratch = Path(directory)
        pending = scratch / "pending.sqlite3"
        seed_pending(pending, completion_seed, dispatch, ack, completion, observation, assess, dispatch_seed)
        with dispatch["connect"](pending) as database:
            waiting = project(database, worker)
        with dispatch["connect"](pending) as database:
            decision = ack["reconcile"](database, dispatch_seed["job_id"], None, seed["timeout_tick"],
                                        completion_seed["ack_timeout"])
            if decision != "timeout_held":
                raise SystemExit("FAIL: expected an acknowledgment timeout")
        with dispatch["connect"](pending) as database:
            timed_out = project(database, worker)

        successor = scratch / "reassigned.sqlite3"
        receipt = completion["seed_ledger"](successor, completion_seed, dispatch_seed, dispatch,
                                            ack, observation, assess)
        with dispatch["connect"](successor) as database:
            if completion["complete"](database, receipt, seed["completion_tick"]) != "completion_recorded":
                raise SystemExit("FAIL: expected a verified completion")
            released = project(database, worker)
            if released["available_slots"] != 1 or released["queued"] != [completion_seed["next_job"]]:
                raise SystemExit("FAIL: completion did not make the worker available")
            next_result = completion["dispatch_next"](database, dispatch["handoff"], completion_seed["next_job"],
                                                      observation, assess, seed["reassignment_tick"])
            if next_result != "dispatch_recorded":
                raise SystemExit("FAIL: queued job did not take the released slot")
        with dispatch["connect"](successor) as database:
            reassigned = project(database, worker)
    if scratch.exists():
        raise SystemExit("FAIL: dashboard ledger scratch directory remains")
    snapshots = dict(zip(LABELS, (waiting, timed_out, reassigned)))
    if snapshots != seed["expected"]:
        raise SystemExit("FAIL: unexpected dashboard snapshots")
    return {"snapshots": snapshots, "intermediate_available_slots": released["available_slots"], "scratch_removed": True}


def readout(label, rows, empty):
    items = "".join(f"<li>{text}</li>" for text in rows) or f'<li class="empty">{empty}</li>'
    return f'<section class="card" aria-label="{label}"><h3>{label}</h3><ul>{items}</ul></section>'


def render(report):
    buttons = []
    panels = []
    for number, (key, state) in enumerate(report["snapshots"].items()):
        label = LABELS[key]
        pressed = "true" if number == 0 else "false"
        hidden = "" if number == 0 else " hidden"
        buttons.append(f'<button type="button" aria-controls="{key}" aria-pressed="{pressed}">{label}</button>')
        active = [
            f'<strong class="active-job">{escape(row["job"])}</strong>'
            f'<code class="lease">{escape(row["lease"])}</code>'
            f'<span class="ack {row["acceptance"]}">{ACCEPTANCE[row["acceptance"]]}</span>'
            for row in state["active"]
        ]
        queue = [f'<strong class="queued-job">{escape(job)}</strong>' for job in state["queued"]]
        history = [
            f'<strong class="completed-job">{escape(item["job"])}</strong><span>Completed at tick {item["tick"]}</span>'
            for item in state["completed"]
        ]
        panels.append(f'''
<section id="{key}" aria-label="{label}" class="snapshot"{hidden}>
  <div class="summary">
    <h2>{escape(state["worker"])}</h2>
    <p><strong class="available">{state["available_slots"]}</strong> available slots</p>
  </div>
  <div class="cards">
    {readout("Active lease", active, "No active lease")}
    {readout("Queued jobs", queue, "Queue empty")}
    {readout("Completion history", history, "No completed jobs")}
  </div>
</section>''')
    return (HERE / "dashboard.html").read_text(encoding="utf-8").replace(
        "<!-- snapshots-controls -->", "\n".join(buttons)
    ).replace("<!-- snapshots-content -->", "\n".join(panels))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dashboard", action="store_true", help="Print the self-contained HTML dashboard.")
    args = parser.parse_args()
    report = replay(load_seed(HERE))
    print(render(report) if args.dashboard else json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
