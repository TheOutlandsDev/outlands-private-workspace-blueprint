#!/usr/bin/env python3
"""Verify pinned fictional operations scenarios with the public Workbench CLI."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "examples/sample-events.json": (312, "b193f97d96911e8114fb96bb05470240245c82a475c9db1fe54ca0c93a3be41a"),
    "examples/sample-scenario.json": (3273, "7af343d5f204f6c0e31c5bb12c63b24196742af9a1244b31ec50225f661fed04"),
    "operations_analytics/__init__.py": (93, "ba6fbad6600e8af9fc13ef2643c3ac6275b48949f1769dfdf29c077e410c08ca"),
    "operations_analytics/application.py": (15103, "fc09d13d7464e7e72f3ca99116ec46375db8bedc1b9197dd037eea5279246b2e"),
    "operations_analytics/contracts.py": (4060, "6117a6db0a4a1e98a49d8982d2d03b25af3ad573ddb1f5b2a9cabd08739c6614"),
    "operations_analytics/engines/__init__.py": (46, "7582159ca461e5fa0ebd5ff31e4c83668376a41e0cdf1e3108b031f20c9b215e"),
    "operations_analytics/engines/capacity.py": (1544, "ffc9b66d94de121bdadaf91e937e584d51fb1cafdfc5e1521e05a1eaeb7ea421"),
    "operations_analytics/engines/dispatch.py": (1901, "2156f60123f9da8b0f7ffd09260b5d6554d70ed398ec323e136d3689c2e80ec1"),
    "operations_analytics/engines/events.py": (2442, "23aaf80a8e47f6867bb77520aee8aa1cc099fbb2f5f5ba2af3511e242f386a8c"),
    "operations_analytics/engines/inventory.py": (1619, "fbe8769a4f53293aff9b8a31f26352277786083be9e8f614febe56900eb5902b"),
    "operations_analytics/engines/process.py": (1871, "10429bf7ff61f4e4eb97075bbb71b8887e5812d50ed8bc166bd2d29be6698990"),
    "operations_analytics/planning_report.py": (4068, "943a50a9cd9157cad9aafa84309e42a17ad01ec850aa2b4e95f1512b4528b36e"),
    "operations_analytics/runtime.py": (6858, "765134239a82d37a3683e5d3a652b0e71ea5e62c0a555f29942d9e21d83ff1fe"),
    "operations_analytics/schema.sql": (1428, "62be9e9e9b7ffcd1bf68c7ae1b7822c46aa4f0758e897305af6f173d5161f71c"),
    "operations_analytics/vendor/__init__.py": (46, "7582159ca461e5fa0ebd5ff31e4c83668376a41e0cdf1e3108b031f20c9b215e"),
    "operations_analytics/vendor/store_io.py": (7899, "0fcb16eecf1abed7d83ec9cf603a7b25cf4bea5e15be301d1ff2e76a67ab81e0"),
    "workbench.py": (3359, "7974aaa9506167b2ab869220575b91603ddd555e57a5395a537881aab99fdf7b"),
}
FIXTURES = ("sample-scenario.json", "sample-events.json")
PROJECT = "sample-operations"
CAPACITY = dict(
    id="base", demand_units=150, people=3, productive_minutes_per_person=336.0,
    whole_unit_capacity=201, shortfall_units=0, surplus_units=51,
    minimum_people_under_assumptions=3, assumption_only=True,
)
ELIGIBLE = ["ready-a", "ready-b"]
BLOCKED = {
    "blocked-b": ["PREREQUISITES_INCOMPLETE", "NO_DOWNSTREAM_CAPACITY"],
    "held-a": ["ACTIVE_HOLD"],
}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def regular_bytes(path):
    require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular file: {path.name}")
    return path.read_bytes()


def verify_pins(source, stage=None):
    for name, (size, digest) in PINNED_FILES.items():
        path = source / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular Workbench file: {name}")
        with path.open("rb") as reader:
            data = reader.read(size + 1)
        require(len(data) == size and sha256(data).hexdigest() == digest,
                f"Public Workbench file differs from its pin: {name}")
        if stage is not None:
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


def cli(runtime, workspace, command, *args):
    run = subprocess.run(
        [sys.executable, "-E", "-s", "-B", "workbench.py", "--workspace", str(workspace), command, *args],
        cwd=runtime, env={"LC_ALL": "C.UTF-8", "PATH": str(runtime)},
        stdin=subprocess.DEVNULL, capture_output=True, timeout=25,
    )
    require(run.returncode == 0 and run.stderr == b"", f"Unexpected status from {command}.")
    lock = workspace / ".session-lock"
    require(not lock.exists() and not lock.is_symlink(), "CLI left a session lock.")
    return json.loads(run.stdout)


def verify_fixtures(runtime, workspace):
    for name in FIXTURES:
        data = regular_bytes(workspace / "inbox" / name)
        require((len(data), sha256(data).hexdigest()) == PINNED_FILES[f"examples/{name}"]
                and data == regular_bytes(runtime / "examples" / name),
                f"Seeded fixture differs from its pin: {name}")


def verified_revision(runtime, workspace, receipt, sequence, parent, inserted_events):
    shown = cli(runtime, workspace, "show", "--project", PROJECT, "--revision", str(sequence))
    expected_hash = sha256(canonical(dict(project_id=PROJECT, sequence=sequence, parent=parent,
                                         scenario=shown["scenario"]))).hexdigest()
    require(receipt == dict(project_id=PROJECT, sequence=sequence, revision_sha256=expected_hash,
                            created=True, inserted_events=inserted_events)
            and shown["sequence"] == sequence and shown["parent_sha256"] == parent
            and shown["revision_sha256"] == expected_hash, "Stored revision, event count, or parent pin differed.")
    return shown


def verified_plan(runtime, workspace, revision):
    output = cli(runtime, workspace, "plan", "--project", PROJECT, "--revision", str(revision["sequence"]))
    require(output["sequence"] == revision["sequence"] and output["revision_sha256"] == revision["revision_sha256"]
            and output["project_id"] == PROJECT and output["mode"] == "LOCAL_ADVISORY_ANALYTICS"
            and all(output[key] is False for key in
                    ("external_system_writes", "production_execution_authorized", "purchase_authorized")),
            "Plan revision or advisory settings differed.")
    return output


def verify_dispatch(result):
    ranked = result["ranked"]
    require(result["policy_id"] == "sample-policy-v1"
            and [row["id"] for row in ranked] == ELIGIBLE
            and [row["rank"] for row in ranked] == [1, 2]
            and [row["priority_score"] for row in ranked] == [0.6, 0.55]
            and all(row["eligible"] is True and row["proposal_only"] is True for row in ranked)
            and result["blocked"] == [dict(id=name, eligible=False, reasons=reasons)
                                      for name, reasons in BLOCKED.items()]
            and result["execution_authorized"] is False and result["trained_model"] is False,
            "Dispatch order, scores, blockers or policy flags differed.")


def verify_completion(plan, units, event_count, alpha):
    snapshot = plan["snapshot"]
    require(snapshot["completed_units"] == units and snapshot["completion_events"] == event_count
            and snapshot["family_units"] == {"alpha": alpha, "beta": 15} and snapshot["reconciled"] is True
            and snapshot["window_start_inclusive"] == "2030-01-12T08:00:00.000000+00:00"
            and snapshot["window_end_exclusive"] == "2030-01-12T16:00:00.000000+00:00",
            "Completion totals or inclusive/exclusive reporting window differed.")


def normalized_events(fixture, batch):
    rows = {}
    for event in fixture["completions"] + batch:
        occurred_at = datetime.fromisoformat(event["occurred_at"]).astimezone(timezone.utc)
        normalized = dict(event, occurred_at=occurred_at.isoformat(timespec="microseconds"))
        key = (event["source"], event["event_id"])
        require(key not in rows or rows[key] == normalized, "Seeded retry has mismatched event content.")
        rows[key] = normalized
    return [rows[key] for key in sorted(rows)]


def verify_ledger(database, first, second, fixture, batch):
    expected_revisions = [
        (rev["sequence"], rev["revision_sha256"], rev["parent_sha256"], canonical(rev["scenario"]).decode())
        for rev in (first, second)
    ]
    expected = []
    for event in normalized_events(fixture, batch):
        raw = canonical(event)
        expected.append((event["source"], event["event_id"], sha256(raw).hexdigest(), raw.decode()))
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        require(connection.execute("""
            SELECT sequence,revision_sha256,parent_sha256,scenario_json
            FROM revisions WHERE project_id=? ORDER BY sequence
        """, (PROJECT,)).fetchall() == expected_revisions, "Stored revision chain or scenario bytes differed.")
        require(connection.execute("""
            SELECT source,event_id,payload_sha256,payload_json
            FROM completion_events WHERE project_id=? ORDER BY source,event_id
        """, (PROJECT,)).fetchall() == expected and len(expected) == 4,
                "Stored completion identity, payload or hash differed.")
        require(connection.execute("PRAGMA quick_check").fetchall() == [("ok",)]
                and connection.execute("PRAGMA foreign_key_check").fetchall() == [],
                "Disposable SQLite integrity check failed.")


def replay(runtime, workspace):
    initial = cli(runtime, workspace, "init")
    database = workspace / "database/analytics.sqlite3"
    require(initial == {"status": "INITIALIZED", "projects": []} and stat.S_ISREG(database.lstat().st_mode),
            "Expected a fresh disposable SQLite index.")
    verify_fixtures(runtime, workspace)
    fixture = json.loads(regular_bytes(workspace / "inbox/sample-scenario.json"))
    batch = json.loads(regular_bytes(workspace / "inbox/sample-events.json"))
    imported = cli(runtime, workspace, "import", "--file", "inbox/sample-scenario.json")
    first = verified_revision(runtime, workspace, imported, 1, None, 3)
    baseline = verified_plan(runtime, workspace, first)
    require(baseline["capacity"] == [CAPACITY], "Seeded capacity or staffing estimates differed.")
    verify_dispatch(baseline["dispatch"])
    verify_completion(baseline, 25, 2, 10)

    ingest = ("ingest", "--project", PROJECT, "--file", "inbox/sample-events.json", "--expected")
    added = cli(runtime, workspace, *ingest, first["revision_sha256"])
    second = verified_revision(runtime, workspace, added, 2, first["revision_sha256"], 1)
    require(second["scenario"] == dict(first["scenario"], completions=normalized_events(fixture, batch)),
            "The batch changed scenario data beyond the seeded completion set.")
    verify_completion(verified_plan(runtime, workspace, second), 33, 3, 18)

    before = regular_bytes(database)
    history = cli(runtime, workspace, "history", "--project", PROJECT)
    repeat = cli(runtime, workspace, *ingest, second["revision_sha256"])
    require(repeat == dict(project_id=PROJECT, sequence=2, revision_sha256=second["revision_sha256"],
                           created=False, inserted_events=0)
            and cli(runtime, workspace, "history", "--project", PROJECT) == history
            and regular_bytes(database) == before, "An identical event batch changed SQLite or added a revision.")
    require(verified_plan(runtime, workspace, first) == baseline, "The first revision's plan changed.")
    verify_ledger(database, first, second, fixture, batch)
    verify_fixtures(runtime, workspace)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbench-dir", type=Path, required=True, help="Prepared public CLI with fictional fixtures")
    source = parser.parse_args().workbench_dir.resolve(strict=True)
    with TemporaryDirectory(prefix="operations-analytics-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        verify_pins(source, stage=runtime)
        replay(runtime, scratch / "analytics-review")
        verify_pins(runtime)
        verify_pins(source)
    require(not scratch.exists(), "Disposable SQLite workspace or staged runtime was left behind.")
    print(json.dumps({
        "result": "PASS",
        "capacity": dict(whole_unit_capacity=201, minimum_people_under_assumptions=3),
        "dispatch": dict(eligible=ELIGIBLE, blocked=BLOCKED, execution_authorized=False),
        "completions": dict(initial_units=25, current_units=33, first_revision_units=25, new_events=1,
                            retry_inserted_events=0, retry_created_revision=False, retry_database_unchanged=True),
        "fixture_hashes_unchanged": True,
        "disposable_workspace_cleaned": True,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
