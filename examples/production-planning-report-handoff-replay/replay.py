#!/usr/bin/env python3
"""Replay fictional planning report attachments through the pinned public Workbench CLI."""

import argparse
from contextlib import closing
from copy import deepcopy
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
import runpy
import shutil
import sqlite3
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures/planning-handoff.json"
PROJECT = "fictional-planning-review"
TOTALS = {"remaining_demand": 100, "dock_allocated_quantity": 20,
          "covered_quantity": 60, "uncovered_quantity": 20}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def write_report(directory, plan, csv_files):
    directory.mkdir()
    # This revision identifies the fictional fixture, not a live source record.
    revision = sha256(encode(plan)).hexdigest()
    files = {name: contents.encode("utf-8") for name, contents in csv_files.items()}
    files["plan.json"] = encode(dict(plan, revision_sha256=revision))
    manifest = {
        "format": "outlands-planning-report-v1",
        "project_id": plan["project_id"],
        "revision_sha256": revision,
        "external_system_writes": False,
        "files": {name: {"bytes": len(data), "sha256": sha256(data).hexdigest()} for name, data in files.items()},
    }
    for name, data in files.items():
        (directory / name).write_bytes(data)
    raw_manifest = encode(manifest)
    (directory / "manifest.json").write_bytes(raw_manifest)
    return {"project_id": plan["project_id"], "revision_sha256": revision,
            "manifest_sha256": sha256(raw_manifest).hexdigest()}


def report_inputs(inbox, fixture):
    good = inbox / "valid-report"
    identity = write_report(good, fixture["planning_report"], fixture["csv_files"])

    changed = inbox / "changed-report"
    shutil.copytree(good, changed)
    csv_path = changed / "orders.csv"
    original = csv_path.read_bytes()
    edited = original.replace(b",80,60,20,20,", b",80,61,20,20,", 1)
    require(len(edited) == len(original) and edited != original,
            "The changed-file case must keep the CSV length and change its hash.")
    csv_path.write_bytes(edited)

    inconsistent = deepcopy(fixture["planning_report"])
    inconsistent["products"][0]["allocation"]["conservation"]["uncovered"] = 19
    csv_files = dict(fixture["csv_files"])
    csv_files["orders.csv"] = csv_files["orders.csv"].replace(",80,60,20,20,", ",80,60,19,20,", 1)
    write_report(inbox / "inconsistent-report", inconsistent, csv_files)
    return dict(identity, format="outlands-planning-reference-v1", independently_verified=False, **TOTALS)


def verify_rejections(call, database, saved, plan):
    before = file_hash(database)
    errors = {
        "changed-report": "PLANNING_REPORT_BYTES_CHANGED",
        "inconsistent-report": "PLANNING_CONSERVATION",
    }
    results = {}
    for name, code in errors.items():
        result = call("attach-planning", "--project", PROJECT, "--directory", f"inbox/{name}",
                      "--expected", saved["revision_sha256"], expected_status=2)
        require(result == {"error": code}, f"Unexpected result for {name}.")
        require(file_hash(database) == before, f"Rejection of {name} changed the SQLite bytes.")
        require(call("show", "--project", PROJECT) == saved and call("plan", "--project", PROJECT) == plan,
                f"Rejection of {name} changed the saved revision or report.")
        results[name] = dict(result, revision_unchanged=True, sqlite_unchanged=True)
    return before, results


def verify_database(database, first, saved):
    expected = [
        (PROJECT, 1, first["revision_sha256"], None),
        (PROJECT, 2, saved["revision_sha256"], first["revision_sha256"]),
    ]
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        require(connection.execute("PRAGMA quick_check").fetchall() == [("ok",)], "SQLite integrity check failed.")
        revisions = connection.execute(
            "SELECT project_id, sequence, revision_sha256, parent_sha256 FROM revisions ORDER BY sequence"
        ).fetchall()
    require(revisions == expected, "Expected one initial revision and one report attachment.")


def replay(call, workspace, fixture):
    require(call("init") == {"status": "INITIALIZED", "projects": []}, "The SQLite workspace was not empty.")
    inbox = workspace / "inbox"
    (inbox / "analytics-scenario.json").write_bytes(encode(fixture["analytics_scenario"]))
    reference = report_inputs(inbox, fixture)
    inputs = {path: file_hash(path) for path in inbox.rglob("*") if path.is_file()}

    initial = call("import", "--file", "inbox/analytics-scenario.json")
    first = call("show", "--project", PROJECT, "--revision", "1")
    require(initial["sequence"] == 1 and initial["revision_sha256"] == first["revision_sha256"]
            and "planning_reference" not in first["scenario"], "The initial revision already had a report.")
    attached = call("attach-planning", "--project", PROJECT, "--directory", "inbox/valid-report",
                    "--expected", first["revision_sha256"])
    saved = call("show", "--project", PROJECT)
    plan = call("plan", "--project", PROJECT)
    require(attached == {"project_id": PROJECT, "sequence": 2, "revision_sha256": saved["revision_sha256"],
                         "created": True, "inserted_events": 0}
            and saved["sequence"] == plan["sequence"] == 2
            and plan["revision_sha256"] == saved["revision_sha256"]
            and saved["parent_sha256"] == first["revision_sha256"]
            and saved["scenario"] == dict(first["scenario"], planning_reference=reference)
            and plan["planning_reference"] == reference
            and plan["planning_reference"]["independently_verified"] is False
            and plan["external_system_writes"] is False, "The stored report reference or revision differs.")

    database = workspace / "database/analytics.sqlite3"
    before, rejections = verify_rejections(call, database, saved, plan)
    verify_database(database, first, saved)
    require(file_hash(database) == before, "Readback changed the SQLite bytes.")
    for path, digest in inputs.items():
        require(file_hash(path) == digest, "A fixture file was modified by the replay.")
    return {"valid-report": {"new_revisions": 1, "planning_reference": plan["planning_reference"]}, **rejections}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbench-dir", type=Path, required=True, help="Prepared pinned public CLI")
    source = parser.parse_args().workbench_dir.resolve(strict=True)
    verify_pins = runpy.run_path(str(HERE.parent / "operations-analytics-workbench-replay/replay.py"))["verify_pins"]
    cli = runpy.run_path(str(HERE.parent / "inventory-reorder-planning-replay/replay.py"))["cli"]
    original = FIXTURE.read_bytes()
    with TemporaryDirectory(prefix="production-planning-handoff-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        workspace = scratch / "report-review"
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
