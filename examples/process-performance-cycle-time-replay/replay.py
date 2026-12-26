#!/usr/bin/env python3
"""Replay fictional process measurements through the pinned public Workbench CLI."""

import argparse
from contextlib import closing
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sqlite3
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures/process-runs.json"
PROJECT = "fictional-process-cell"
PARTITION_ERROR = {"error": "PROCESS_TIME_PARTITION_INVALID"}
PROCESS_METRICS = {
    "id": "fictional-assembly-cell",
    "availability_fraction": 0.75,
    "performance_fraction": 5 / 6,
    "quality_fraction": 0.9,
    "oee_fraction": 0.5625,
    "observed_minutes_per_unit": 2.4,
    "total_units": 150,
    "good_units": 135,
    "declared_inputs_unverified": True,
}
COMPLETE_RUN = dict(PROCESS_METRICS, cycle_sample_count=4, median_minutes=4.0,
                    p90_minutes_linear_interpolation=7.1)
NO_CYCLE_SAMPLES = dict(PROCESS_METRICS, cycle_sample_count=0, median_minutes=None,
                        p90_minutes_linear_interpolation=None)


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_plan(plan, receipt, sequence, expected):
    require(receipt["project_id"] == plan["project_id"] == PROJECT
            and receipt["sequence"] == plan["sequence"] == sequence
            and plan["revision_sha256"] == receipt["revision_sha256"]
            and receipt["created"] is True and receipt["inserted_events"] == 0,
            "The plan did not match its saved revision.")
    require(plan["process"] == [expected], "The process metrics differ from the seeded result.")
    metrics = plan["process"][0]
    require(metrics["declared_inputs_unverified"] is True
            and plan["production_execution_authorized"] is False
            and plan["external_system_writes"] is False,
            "The process plan must remain advisory.")
    return metrics


def verify_rejection(call, database, first, second, complete_plan, sampleless_plan):
    before = file_hash(database)
    rejected = call("import", "--file", "inbox/inconsistent_run_time.json",
                    "--expected", second["revision_sha256"], expected_status=2)
    require(rejected == PARTITION_ERROR, "The inconsistent record must return only the partition error.")
    require(file_hash(database) == before, "Rejection changed the SQLite bytes.")
    require(call("plan", "--project", PROJECT) == sampleless_plan
            and call("plan", "--project", PROJECT, "--revision", "1") == complete_plan,
            "The rejected process run changed a saved plan.")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        require(connection.execute("PRAGMA quick_check").fetchall() == [("ok",)], "SQLite integrity check failed.")
        revisions = connection.execute(
            "SELECT project_id, sequence, revision_sha256, parent_sha256 FROM revisions ORDER BY sequence"
        ).fetchall()
    require(revisions == [(PROJECT, 1, first["revision_sha256"], None),
                         (PROJECT, 2, second["revision_sha256"], first["revision_sha256"])],
            "Unexpected SQLite revision chain.")
    require(file_hash(database) == before, "Readback changed the SQLite bytes.")
    return dict(rejected, saved_plans_unchanged=True, sqlite_unchanged=True)


def replay(call, workspace, fixture):
    require(call("init") == {"status": "INITIALIZED", "projects": []},
            "The disposable workspace was not empty.")
    inputs = {}
    for name in ("complete_run", "no_cycle_samples", "inconsistent_run_time"):
        measurement = dict(fixture["process"], **fixture["cases"][name])
        scenario = dict(fixture["scenario"], process=[measurement])
        path = workspace / "inbox" / f"{name}.json"
        path.write_text(json.dumps(scenario, sort_keys=True) + "\n", encoding="utf-8")
        inputs[path] = file_hash(path)

    first = call("import", "--file", "inbox/complete_run.json")
    complete_plan = call("plan", "--project", PROJECT, "--revision", "1")
    complete = verify_plan(complete_plan, first, 1, COMPLETE_RUN)

    second = call("import", "--file", "inbox/no_cycle_samples.json", "--expected", first["revision_sha256"])
    sampleless_plan = call("plan", "--project", PROJECT, "--revision", "2")
    sampleless = verify_plan(sampleless_plan, second, 2, NO_CYCLE_SAMPLES)

    database = workspace / "database/analytics.sqlite3"
    rejected = verify_rejection(call, database, first, second, complete_plan, sampleless_plan)
    for path, digest in inputs.items():
        require(file_hash(path) == digest, "A generated process scenario was modified.")
    return {"complete_run": complete, "no_cycle_samples": sampleless, "inconsistent_run_time": rejected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbench-dir", type=Path, required=True, help="Prepared pinned public CLI")
    source = parser.parse_args().workbench_dir.resolve(strict=True)
    # Reuse the neighboring replays' checked Workbench preparation and CLI invocation.
    verify_pins = runpy.run_path(str(HERE.parent / "operations-analytics-workbench-replay/replay.py"))["verify_pins"]
    cli = runpy.run_path(str(HERE.parent / "inventory-reorder-planning-replay/replay.py"))["cli"]
    original = FIXTURE.read_bytes()
    with TemporaryDirectory(prefix="process-performance-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        workspace = scratch / "process-review"
        verify_pins(source, stage=runtime)
        results = replay(partial(cli, runtime, workspace), workspace, json.loads(original))
        verify_pins(runtime)
        verify_pins(source)
    require(not scratch.exists(), "Disposable SQLite workspace or staged runtime was left behind.")
    require(file_hash(FIXTURE) == sha256(original).hexdigest(), "Fixture hash changed.")
    print(json.dumps({"result": "PASS", "cases": results, "fixture_hashes_unchanged": True,
                      "disposable_workspace_cleaned": True}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
