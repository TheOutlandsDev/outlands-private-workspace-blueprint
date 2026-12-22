"""Join the fictional Workload Engineering and Compute Fabric SQLite replays."""

import json
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
EXAMPLES = {
    "tracker": "program-tracker-board-handoff",
    "intake": "workload-engineering-intake",
    "dispatch": "compute-fabric-dispatch-handoff",
    "ack": "compute-fabric-worker-acknowledgment",
    "completion": "compute-fabric-completion-release",
    "capacity": "resource-capacity-replay",
}
SCHEMA = """
CREATE TABLE workload_links (
    intake_job_id INTEGER PRIMARY KEY REFERENCES intake_jobs (job_id),
    fabric_job_id TEXT NOT NULL UNIQUE REFERENCES jobs (job_id)
);
"""


def fixture(directory):
    return json.loads((directory / "seed.json").read_text(encoding="utf-8"))


def select_worker(database, intake_id, observation, assess, tick):
    with database:
        database.execute("BEGIN IMMEDIATE")
        prior = database.execute(
            "SELECT fabric_job_id FROM workload_links WHERE intake_job_id = ?", (intake_id,)
        ).fetchone()
        if prior is not None:
            return prior[0]
        selected = assess(observation)
        if selected["decision"] != "eligible":
            raise SystemExit("FAIL: fictional worker is not eligible for selection")
        fabric_id = f"fabric-intake-{intake_id}"
        database.execute("""
            INSERT INTO jobs VALUES (?, ?, ?, ?, 'queued', 'selected', ?)
        """, (fabric_id, selected["worker"], selected["target_filesystem"], tick, tick))
        database.execute("INSERT INTO workload_links VALUES (?, ?)", (intake_id, fabric_id))
    return fabric_id


def prepare(path, tools, presets, seed, observation, assess):
    tracker = tools["tracker"]
    connect = tracker["connect"]
    schema = "".join(tools[name]["SCHEMA"] for name in ("tracker", "intake", "dispatch", "ack", "completion"))
    primary = presets["intake"]
    with connect(path) as database:
        database.executescript(schema + SCHEMA)
        if tracker["import_revision"](database, presets["tracker"]["revisions"][0]) != "imported":
            raise SystemExit("FAIL: board fixture did not import")
        jobs = []
        for candidate in (primary, seed["successor"]):
            result = tools["intake"]["submit"](database, candidate["request"], candidate["approval"])
            if result["decision"] != "queued":
                raise SystemExit("FAIL: fictional approval did not reach intake")
            jobs.append(select_worker(database, result["job_id"], observation, assess, seed["clock"]["select"]))
        with database:
            database.execute("INSERT INTO expected_results VALUES (?, ?)",
                             (jobs[0], presets["completion"]["result"]["sha256"]))
    return jobs


def dispatch_job(database, tools, job, observation, assess, tick):
    return tools["completion"]["dispatch_next"](database, tools["dispatch"]["handoff"], job,
                                                observation, assess, tick)


def process_worker(path, job, case, tools, presets, seed, observation, assess):
    connect = tools["tracker"]["connect"]
    clock = seed["clock"]
    timeout = presets["completion"]["ack_timeout"]
    primary = presets["intake"]
    if case["receipt"] == "missing":
        with connect(path) as database:
            ack = tools["ack"]["reconcile"](database, job, None, clock["timeout"], timeout)
        with connect(path) as database:
            intake = tools["intake"]["submit"](database, primary["request"], primary["approval"])
            retry_job = select_worker(database, intake["job_id"], observation, assess, clock["retry"])
            retry = dispatch_job(database, tools, retry_job, observation, assess, clock["retry"])
        return {"acknowledgment": ack, "completion": None, "intake_retry": intake,
                "linked_retry_job": retry_job, "dispatch_retry": retry}

    with connect(path) as database:
        lease, worker = database.execute(
            "SELECT lease_id, worker FROM reservations WHERE job_id = ?", (job,)
        ).fetchone()
        identity = {"job_id": job, "worker": worker, "lease_id": lease}
        ack = tools["ack"]["reconcile"](database, job, identity, clock["acknowledge"], timeout)
        text = presets["completion"]["result"]["text"]
        received = case.get("result_override", text)
        result = tools["completion"]["complete"](database, {**identity, "result_text": received}, clock["complete"])
    return {"acknowledgment": ack, "completion": result}


def links(database):
    return [list(row) for row in database.execute("""
        SELECT cards.item_id, workload_links.intake_job_id, fabric_job_id
        FROM workload_links JOIN intake_jobs ON intake_jobs.job_id = workload_links.intake_job_id
        JOIN cards USING (card_id) ORDER BY workload_links.intake_job_id
    """)]


def replay_case(path, case, tools, presets, seed, observation, assess):
    connect = tools["tracker"]["connect"]
    clock = seed["clock"]
    first, next_job = prepare(path, tools, presets, seed, observation, assess)
    with connect(path) as database:
        outcome = {
            "initial_dispatch": dispatch_job(database, tools, first, observation, assess, clock["dispatch"]),
            "next_before_resolution": dispatch_job(database, tools, next_job, observation, assess, clock["blocked"]),
        }
    outcome.update(process_worker(path, first, case, tools, presets, seed, observation, assess))
    with connect(path) as database:
        outcome["held_before_next"] = tools["completion"]["snapshot"](database)["held_leases"]
        outcome["next_after_resolution"] = dispatch_job(database, tools, next_job, observation, assess, clock["next"])
    with connect(path) as database:
        outcome["links"] = links(database)
        outcome["intake_job_count"] = database.execute("SELECT count(*) FROM intake_jobs").fetchone()[0]
        outcome["acceptances"] = tools["ack"]["acceptance_rows"](database)
        outcome["ledger"] = tools["completion"]["snapshot"](database)
    if outcome != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **outcome}


def main():
    paths = {name: HERE.parent / directory for name, directory in EXAMPLES.items()}
    tools = {name: run_path(str(path / "replay.py")) for name, path in paths.items()}
    presets = {name: fixture(paths[name]) for name in ("tracker", "intake", "completion", "capacity")}
    capacity = presets["capacity"]
    sample = capacity["cases"]["eligible_worker"]["sample"]
    measure = run_path(str(tools["capacity"]["HEADROOM"]))["measured_available"]

    def assess(observation):
        return tools["capacity"]["assess"](observation, capacity["job"]["required_bytes"], measure)

    seed = fixture(HERE)
    with TemporaryDirectory(prefix="workload-lifecycle-") as directory:
        scratch = Path(directory)
        cases = [replay_case(scratch / f"case-{index}.sqlite3", case, tools, presets, seed, sample, assess)
                 for index, case in enumerate(seed["cases"], start=1)]
    if scratch.exists():
        raise SystemExit("FAIL: workload lifecycle ledger scratch directory remains")
    print(json.dumps({"cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
