#!/usr/bin/env python3
"""Exercise order revision and rejection through the pinned public planning CLI."""

import argparse
from contextlib import closing
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures/order-cases.json"
LOCK = HERE / "runtimes.lock.json"
PROJECT = "sample-workshop"
ORDER = "sample-order-002"
ORDER_FIXTURE = "sample-order-revision.json"
BASE_FIXTURE = "sample-project.json"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def verify_source(source, pins, stage=None):
    for name, pin in pins.items():
        path = source / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular public Workbench file: {name}")
        with path.open("rb") as reader:
            data = reader.read(pin["bytes"] + 1)
        require(len(data) == pin["bytes"] and sha256(data).hexdigest() == pin["sha256"],
                f"Public Workbench file differs from its pin: {name}")
        if stage is not None:
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


def install_dependencies(runtime, wheelhouse, scratch, env):
    venv = scratch / "venv"
    subprocess.run([sys.executable, "-I", "-m", "venv", str(venv)], env=env, check=True, timeout=90)
    python = venv / "bin/python"
    pip = [str(python), "-I", "-B", "-m", "pip", "--isolated", "--disable-pip-version-check"]
    subprocess.run([*pip, "install", "--quiet", "--no-index", "--no-cache-dir", "--only-binary=:all:",
                    "--require-hashes", "--find-links", str(wheelhouse), "-r", str(runtime / "requirements.txt")],
                   env=env, check=True, timeout=90)
    subprocess.run([*pip, "check"], env=env, check=True, capture_output=True, timeout=25)
    return python


def cli(python, runtime, workspace, env, command, *args, expected_status=0):
    result = subprocess.run(
        [str(python), "-E", "-s", "-B", "workbench.py", "--workspace", str(workspace), command, *args],
        cwd=runtime, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=25,
    )
    require(result.returncode == expected_status and result.stderr == b"",
            f"Unexpected Workbench exit status or stderr for {command}.")
    lock = workspace / ".session-lock"
    require(not lock.exists() and not lock.is_symlink(), "Workbench left its session lock.")
    return json.loads(result.stdout)


def database_rows(database):
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        require(connection.execute("PRAGMA quick_check").fetchall() == [("ok",)], "SQLite integrity check failed.")
        return connection.execute(
            "SELECT project_id,sequence,revision_sha256,parent_sha256,snapshot_json "
            "FROM revisions ORDER BY project_id,sequence"
        ).fetchall()


def verify_plan(plan, saved, expected_demand, quantity, version):
    order = next(row for row in plan["current_orders"] if row["order_id"] == ORDER)
    require(plan["project_id"] == PROJECT and plan["sequence"] == saved["sequence"]
            and plan["revision_sha256"] == saved["revision_sha256"]
            and sum(row["remaining_demand"] for row in plan["products"]) == expected_demand
            and order["ordered_quantity"] == quantity and order["row_version"] == version,
            "The revision, order or demand differs from the seeded result.")
    require(plan["external_system_writes"] is False and plan["lot_ids_reserved"] is False
            and plan["shipment_execution_authorized"] is False, "The plan must remain advisory.")


def verify_rejections(call, first, latest, plan, database, history):
    before = file_hash(database)
    cases = (
        ("stale_project", first["revision_sha256"], "REVISION_CONFLICT"),
        ("conflicting_order_version", latest["revision_sha256"], "OPERATION_REFUSED"),
    )
    results = {}
    for name, revision, error in cases:
        result = call("revise-order", "--project", PROJECT, "--file", f"inbox/{name}.json",
                      "--expected", revision, expected_status=2)
        require(result == {"error": error}, f"Unexpected rejection for {name}.")
        require(file_hash(database) == before, f"Rejection of {name} changed the SQLite bytes.")
        require(call("show", "--project", PROJECT) == latest and call("plan", "--project", PROJECT) == plan
                and call("history", "--project", PROJECT) == history and file_hash(database) == before,
                f"Rejection of {name} changed the saved planning state.")
        results[name] = {**result, "new_revisions": 0, "sqlite_unchanged": True}
    return results


def replay(call, workspace, runtime, fixture):
    require(call("init") == {"status": "INITIALIZED", "projects": []}, "The SQLite workspace was not empty.")
    inbox = workspace / "inbox"
    for name in (BASE_FIXTURE, ORDER_FIXTURE):
        require(file_hash(inbox / name) == file_hash(runtime / "examples" / name), f"Fixture copy changed: {name}")
    revised_order = json.loads((inbox / ORDER_FIXTURE).read_bytes())
    for name in ("stale_project", "conflicting_order_version"):
        order = dict(revised_order, **fixture[name])
        order["source_revision_sha256"] = sha256(encode(order)).hexdigest()
        (inbox / f"{name}.json").write_bytes(encode(order))
    fixture_hashes = {path: file_hash(path) for path in inbox.iterdir()}

    imported = call("import", "--file", f"inbox/{BASE_FIXTURE}")
    first = call("show", "--project", PROJECT)
    require(imported == {"project_id": PROJECT, "sequence": 1, "created": True,
                         "revision_sha256": first["revision_sha256"]} and first["parent_sha256"] is None,
            "Expected one initial project revision.")
    verify_plan(call("plan", "--project", PROJECT), first, expected_demand=160, quantity=50, version=1)
    database = workspace / "database/planning.sqlite3"
    original = database_rows(database)

    revised = call("revise-order", "--project", PROJECT, "--file", f"inbox/{ORDER_FIXTURE}",
                   "--expected", first["revision_sha256"])
    latest = call("show", "--project", PROJECT)
    plan = call("plan", "--project", PROJECT)
    require(revised == {"project_id": PROJECT, "sequence": 2, "created": True,
                        "revision_sha256": latest["revision_sha256"]}
            and latest["parent_sha256"] == first["revision_sha256"]
            and latest["project"] == dict(first["project"],
                                         order_history=[*first["project"]["order_history"], revised_order]),
            "Expected one append-only order revision.")
    verify_plan(plan, latest, expected_demand=170, quantity=60, version=2)
    history = call("history", "--project", PROJECT)
    rejected = verify_rejections(call, first, latest, plan, database, history)

    rows = database_rows(database)
    require(len(original) == 1 and len(rows) == 2 and rows[:1] == original
            and rows[0][:4] == (PROJECT, 1, first["revision_sha256"], None)
            and json.loads(rows[0][4]) == first["project"]
            and rows[1][:4] == (PROJECT, 2, latest["revision_sha256"], first["revision_sha256"])
            and json.loads(rows[1][4]) == latest["project"], "The stored revision chain or snapshots differ.")
    require({path: file_hash(path) for path in inbox.iterdir()} == fixture_hashes, "An inbox fixture changed.")
    return {"valid_revision": {"initial_demand": 160, "revised_demand": 170, "historical_demand": 160,
                              "historical_snapshot_unchanged": True, "new_revisions": 1}, **rejected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbench-dir", type=Path, required=True, help="Prepared pinned public source")
    parser.add_argument("--wheelhouse", type=Path, required=True, help="Prepared hash-locked wheels")
    args = parser.parse_args()
    require(sys.platform == "linux" and sys.version_info[:2] == (3, 12), "Use CPython 3.12 on Linux.")
    source = args.workbench_dir.resolve(strict=True)
    wheelhouse = args.wheelhouse.resolve(strict=True)
    fixture = FIXTURE.read_bytes()
    lock = json.loads(LOCK.read_bytes())
    with TemporaryDirectory(prefix="production-planning-order-revision-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        workspace = scratch / "planning-review"
        verify_source(source, lock["files"], stage=runtime)
        env = {"LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin", "TMPDIR": str(scratch), "PIP_CONFIG_FILE": "/dev/null"}
        python = install_dependencies(runtime, wheelhouse, scratch, env)
        cases = replay(partial(cli, python, runtime, workspace, env), workspace, runtime, json.loads(fixture))
        verify_source(runtime, lock["files"])
        verify_source(source, lock["files"])
    require(not scratch.exists(), "Disposable SQLite workspace, environment or runtime was left behind.")
    require(file_hash(FIXTURE) == sha256(fixture).hexdigest(), "Committed fixture hash changed.")
    print(json.dumps({"result": "PASS", "cases": cases, "fixture_hashes_unchanged": True,
                      "dependency_install": "offline, hash-locked wheels", "fixture_files_checked": 5,
                      "workbench_commit": lock["commit"], "disposable_workspace_cleaned": True},
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
