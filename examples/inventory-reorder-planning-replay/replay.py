#!/usr/bin/env python3
"""Replay fictional stock observations through the pinned public Workbench CLI."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures/stock-counts.json"
PROJECT = "fictional-stock-room"
STOCK_ERROR = {"error": "STOCK_OBSERVATION_INVALID"}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def cli(runtime, workspace, command, *args, expected_status=0):
    result = subprocess.run(
        [sys.executable, "-E", "-s", "-B", "workbench.py", "--workspace", str(workspace), command, *args],
        cwd=runtime, env={"LC_ALL": "C.UTF-8", "PATH": str(runtime)},
        stdin=subprocess.DEVNULL, capture_output=True, timeout=25,
    )
    require(result.returncode == expected_status and result.stderr == b"",
            f"Unexpected Workbench exit status or stderr for {command}.")
    require(not (workspace / ".session-lock").exists(), "Workbench left its session lock.")
    return json.loads(result.stdout)


def verify_plan(plan, receipt, sequence, available, position, triggered, order):
    require(receipt["project_id"] == plan["project_id"] == PROJECT
            and receipt["sequence"] == plan["sequence"] == sequence
            and plan["revision_sha256"] == receipt["revision_sha256"]
            and receipt["created"] is True and receipt["inserted_events"] == 0,
            "The plan did not match its saved revision.")
    expected = {
        "id": "fictional-spacer",
        "available_units": available,
        "inventory_position_units": position,
        "reorder_point_units": 35,
        "target_units": 55,
        "reorder_triggered": triggered,
        "proposed_order_units": order,
        "stock_age_calendar_days": 1.0,
        "inbound_assumed_available": True,
        "purchase_authorized": False,
    }
    require(plan["inventory"] == [expected], "The inventory plan differs from the seeded result.")
    item = plan["inventory"][0]
    require(item["reorder_triggered"] is triggered and item["inbound_assumed_available"] is True
            and item["purchase_authorized"] is False and plan["purchase_authorized"] is False
            and plan["external_system_writes"] is False, "The inventory plan must remain advisory.")
    return item


def replay(runtime, workspace, fixture):
    require(cli(runtime, workspace, "init") == {"status": "INITIALIZED", "projects": []},
            "The disposable workspace was not empty.")
    fixture_copies = {}
    for label in ("above_point", "at_point", "invalid_count"):
        item = dict(fixture["item"], on_hand=fixture["on_hand"][label])
        scenario = dict(fixture["scenario"], inventory=[item])
        path = workspace / "inbox" / f"{label}.json"
        path.write_text(json.dumps(scenario, sort_keys=True) + "\n", encoding="utf-8")
        fixture_copies[path] = sha256(path.read_bytes()).hexdigest()

    first = cli(runtime, workspace, "import", "--file", "inbox/above_point.json")
    first_plan = cli(runtime, workspace, "plan", "--project", PROJECT, "--revision", "1")
    above = verify_plan(first_plan, first, 1, available=31, position=36, triggered=False, order=0)

    second = cli(runtime, workspace, "import", "--file", "inbox/at_point.json",
                 "--expected", first["revision_sha256"])
    second_plan = cli(runtime, workspace, "plan", "--project", PROJECT, "--revision", "2")
    at_point = verify_plan(second_plan, second, 2, available=30, position=35, triggered=True, order=24)

    database = workspace / "database/analytics.sqlite3"
    before = sha256(database.read_bytes()).hexdigest()
    rejected = cli(runtime, workspace, "import", "--file", "inbox/invalid_count.json",
                   "--expected", second["revision_sha256"], expected_status=2)
    require(rejected == STOCK_ERROR, "The invalid stock count must return only the stock error.")
    require(cli(runtime, workspace, "plan", "--project", PROJECT) == second_plan
            and cli(runtime, workspace, "plan", "--project", PROJECT, "--revision", "1") == first_plan,
            "The rejected observation changed a saved plan.")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        require(connection.execute("PRAGMA quick_check").fetchall() == [("ok",)], "SQLite integrity check failed.")
        revisions = connection.execute(
            "SELECT project_id, sequence, revision_sha256, parent_sha256 FROM revisions ORDER BY sequence"
        ).fetchall()
    require(revisions == [(PROJECT, 1, first["revision_sha256"], None),
                         (PROJECT, 2, second["revision_sha256"], first["revision_sha256"])],
            "Unexpected SQLite revision chain.")
    require(sha256(database.read_bytes()).hexdigest() == before, "Rejection changed the SQLite bytes.")
    for path, digest in fixture_copies.items():
        require(sha256(path.read_bytes()).hexdigest() == digest, "A generated fixture was modified.")

    return {"above_point": above, "at_point": at_point,
            "invalid_count": dict(rejected, proposals=0, sqlite_unchanged=True)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbench-dir", type=Path, required=True, help="Prepared pinned public CLI")
    source = parser.parse_args().workbench_dir.resolve(strict=True)
    # Reuse the neighboring replay's reviewed Workbench file set and hash checks.
    operations_replay = HERE.parent / "operations-analytics-workbench-replay/replay.py"
    verify_pins = runpy.run_path(str(operations_replay))["verify_pins"]
    original = FIXTURE.read_bytes()
    with TemporaryDirectory(prefix="inventory-reorder-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        workspace = scratch / "stock-review"
        verify_pins(source, stage=runtime)
        results = replay(runtime, workspace, json.loads(original))
        verify_pins(runtime)
        verify_pins(source)
    require(not scratch.exists(), "Disposable SQLite workspace or staged runtime was left behind.")
    require(sha256(FIXTURE.read_bytes()).digest() == sha256(original).digest(), "Fixture hash changed.")
    print(json.dumps({"result": "PASS", "cases": results, "fixture_hashes_unchanged": True,
                      "disposable_workspace_cleaned": True}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
