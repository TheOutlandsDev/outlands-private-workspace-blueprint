#!/usr/bin/env python3
"""Replay pinned SQLite queries and report field validation using fictional data."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "examples/sample-dataset.json": (649, "179dcee9bfd1b117bdda122ca242307c1e523692f477ff6397eb5a2976a4c6b5"),
    "examples/sample-query.json": (366, "f8ade5e3106d135baf591f7844e11b28394d5a2856d95ae194e58c86a3266c10"),
    "examples/sample-report.xml": (841, "740f4f5aa79f8f9e5eb635a5bbf91d85f19a884da6062732a28ba069b67e2739"),
    "query_worker.py": (239, "b96944456dd57631c95acad53ffde76e8541b80e593cd2db1a37b191aac8da11"),
    "sql_report/__init__.py": (102, "1292053abce3e317b2d2a9cca6072c35e214e1baf1f541fee23a3ef18875cd13"),
    "sql_report/application.py": (19770, "1cd621407b40b3ca0b3a552d05a8d134041141ca7d218e356ecade1191a3c3bd"),
    "sql_report/contracts.py": (4980, "047818db7ef2613b35b4235d34c30cb4c190e8f6aa40de1f1a2c69b86bfdb614"),
    "sql_report/engine.py": (5129, "28daa2859d3e5e75dabedfb25f8736eee68f6a034811e46e4749f92d6a890f46"),
    "sql_report/jobs.py": (4025, "6b76e9017638c4f59534acc0ecb0c8c0e9bf5d72e9131d4f50bceaed00b255a9"),
    "sql_report/preflight.py": (2077, "d0257c601856ed70f365fc4b22d136dc78f7f276de617dc4c7514563d5ca70f2"),
    "sql_report/report_xml.py": (5068, "4188b52aeddef1c512a6915af5a426e662003e7d3addf45d559465b099ef775e"),
    "sql_report/runtime.py": (6934, "2f25a4487a11cd643caca9fc87256ef91423ffdd1d81450f06eadff4d2f66884"),
    "sql_report/schema.sql": (2027, "6219afb1eeeba76623f2c4d71c77c57bbc4c8f1074753ee298469dcc82ec76ca"),
    "sql_report/snapshots.py": (1574, "8d3b79a42541ef71a72a4472be537e94df761f3d4e1a3b67daaf6ec303a79aa3"),
    "sql_report/vendor/__init__.py": (52, "eb915053ace1e183fa0d7d12bdadb8dc403c8abb4b10f93fb4a003112de19c2c"),
    "sql_report/vendor/store_io.py": (7899, "0fcb16eecf1abed7d83ec9cf603a7b25cf4bea5e15be301d1ff2e76a67ab81e0"),
    "workbench.py": (4122, "f052f5732dda8e49246ef70ef53ec95023d13fd934652bc9fa1516af616da208"),
}

DATASET = "sample-dataset.json"
QUERY = "sample-query.json"
REPORT = "sample-report.xml"
COLUMNS = ["group_name", "total_quantity"]
BASELINE_ROWS = [["alpha", 8], ["beta", 11]]
FILTERED_ROWS = [["alpha", 5], ["beta", 11]]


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


def request(runtime, workspace, command, name, payload):
    relative = f"inbox/{name}.json"
    with (workspace / relative).open("xb") as output:
        output.write(canonical(payload))
    return cli(runtime, workspace, command, "--file", relative)


def verify_fixtures(runtime, workspace):
    for name in (DATASET, QUERY, REPORT):
        seeded = regular_bytes(workspace / "inbox" / name)
        require((len(seeded), sha256(seeded).hexdigest()) == PINNED_FILES[f"examples/{name}"]
                and seeded == regular_bytes(runtime / "examples" / name),
                f"The seeded fixture differs from its pin: {name}")


def materialize(runtime, workspace, database):
    imported = cli(runtime, workspace, "import", "--file", f"inbox/{DATASET}")
    definition = json.loads(regular_bytes(workspace / "inbox" / DATASET))
    dataset_id = definition["dataset_id"]
    dataset_sha = sha256(canonical(definition)).hexdigest()
    require(imported == dict(dataset_id=dataset_id, dataset_sha256=dataset_sha, created=True),
            "The imported dataset differed from the fictional dataset pin.")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        rows = connection.execute(
            "SELECT dataset_id,dataset_sha256,snapshot_file,snapshot_sha256,dataset_json FROM datasets"
        ).fetchall()
    require(len(rows) == 1, "Expected one registered dataset.")
    saved_id, saved_sha, relative, snapshot_sha, saved_definition = rows[0]
    require((saved_id, saved_sha, saved_definition) == (dataset_id, dataset_sha, canonical(definition).decode())
            and re.fullmatch(r"snapshots/[0-9a-f]{32}\.sqlite3", relative), "Unexpected snapshot registration.")
    snapshot = workspace / relative
    require(sha256(regular_bytes(snapshot)).hexdigest() == snapshot_sha, "Materialized snapshot hash differed.")
    with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro&immutable=1", uri=True)) as connection:
        connection.execute("PRAGMA trusted_schema=OFF")
        require(connection.execute("SELECT name FROM sqlite_schema ORDER BY name").fetchall()
                == [("groups",), ("items",)], "Unexpected snapshot tables.")
        for table, statement in zip(definition["tables"], (
            "SELECT group_id,group_name FROM groups ORDER BY group_id",
            "SELECT item_id,group_id,quantity,note FROM items ORDER BY item_id",
        )):
            require(connection.execute(statement).fetchall() == [tuple(row) for row in table["rows"]],
                    "Materialized rows differ from the seeded dataset.")
    return snapshot, dict(dataset_id=dataset_id, dataset_sha256=dataset_sha, snapshot_sha256=snapshot_sha)


def revision(runtime, workspace, kind, saved):
    identifier = saved["identifier"]
    reopened = cli(runtime, workspace, "show", "--kind", kind, "--id", identifier, "--version", "1")
    content = {key: reopened[key] for key in ("kind", "version", "parent_sha256", "definition")}
    require(saved["created"] is True and reopened["kind"] == kind and reopened["version"] == 1
            and reopened["parent_sha256"] is None
            and saved["sha256"] == reopened["sha256"] == sha256(canonical(content)).hexdigest(),
            "Saved revision differs from its pinned content.")
    return reopened


def artifact(runtime, workspace, command, name, request_data, kind, context):
    response = request(runtime, workspace, command, name, request_data)
    identifier = response["artifact_id"]
    require(response["saved"] is True and response["status"] == "completed"
            and re.fullmatch(r"[0-9a-f]{32}", identifier), "Worker did not save completed evidence.")
    stored = cli(runtime, workspace, "show", "--kind", "artifact", "--id", identifier)
    payload = stored["payload"]
    require(stored["artifact_id"] == payload["artifact_id"] == identifier and stored["kind"] == payload["kind"] == kind
            and payload["context"] == context and payload["format"] == "outlands-sql-artifact-v1"
            and response["artifact_sha256"] == stored["artifact_sha256"] == sha256(canonical(payload)).hexdigest()
            and stored["review"] == {"status": "pending", "row_version": 0}, "Saved artifact or input pins differed.")
    return stored


def grouped_query(runtime, workspace, query, snapshot_context, minimum, rows):
    request_data = dict(query_id=query["definition"]["query_id"], expected_query_sha256=query["sha256"],
                        expected_dataset_sha256=snapshot_context["dataset_sha256"],
                        dataset_id=snapshot_context["dataset_id"], bindings=dict(minimum=minimum))
    context = dict(query=query, **snapshot_context, bindings=dict(minimum=minimum))
    saved = artifact(runtime, workspace, "run", f"query-minimum-{minimum}", request_data, "query", context)
    require(saved["payload"]["result"] == dict(
        status="completed", columns=COLUMNS, rows=rows, truncated=False, mode="query",
        query_executed=True, worker_executed=True,
    ), f"Query results differed at minimum={minimum}.")
    return saved


def validate_report(runtime, workspace, snapshot_context, identifier, raw, valid):
    name = f"inbox/{identifier}.xml"
    with (workspace / name).open("xb") as output:
        output.write(raw)
    source_sha = sha256(raw).hexdigest()
    saved = cli(runtime, workspace, "save-report", "--file", name, "--source-sha", source_sha,
                "--id", identifier, "--title", "Fictional report validation")
    report = revision(runtime, workspace, "report", saved)
    require(report["definition"]["report"]["source_sha256"] == source_sha,
            "Report source hash differed from the saved definition.")
    request_data = dict(report_id=identifier, expected_report_sha256=report["sha256"],
                        expected_dataset_sha256=snapshot_context["dataset_sha256"],
                        dataset_id=snapshot_context["dataset_id"], bindings=dict(minimum=0))
    context = dict(report=report, **snapshot_context, bindings=dict(minimum=0))
    item = artifact(runtime, workspace, "validate-report", f"validate-{identifier}", request_data, "validation", context)
    result = item["payload"]["result"]
    expected = COLUMNS if valid else ["group_name", "renamed_quantity"]
    require(result["status"] == "completed" and result["valid"] is valid
            and result["rendered"] is False and result["external_connections_used"] is False
            and result["worker_executed"] is True and len(result["datasets"]) == 1,
            f"Unexpected report validation status for {identifier}.")
    dataset = result["datasets"][0]
    inspection = dataset["inspection"]
    require(dataset["dataset"] == "summary" and dataset["expected_columns"] == expected
            and dataset["passed"] is valid and inspection["columns"] == COLUMNS
            and inspection["status"] == "completed" and inspection["mode"] == "inspect"
            and inspection["truncated"] is False and inspection["query_executed"] is False,
            "Report field result differs from the pinned query columns.")
    return item


def replay(runtime, workspace):
    initial = cli(runtime, workspace, "init")
    database = workspace / "database/workbench.sqlite3"
    require(initial == {"status": "INITIALIZED", "datasets": []} and stat.S_ISREG(database.lstat().st_mode),
            "Expected a fresh disposable SQLite index.")
    verify_fixtures(runtime, workspace)
    snapshot, context = materialize(runtime, workspace, database)
    before = regular_bytes(snapshot)

    saved = cli(runtime, workspace, "save-query", "--file", f"inbox/{QUERY}")
    query = revision(runtime, workspace, "query", saved)
    require(query["definition"] == json.loads(regular_bytes(workspace / "inbox" / QUERY)), "Query fixture changed.")
    baseline = grouped_query(runtime, workspace, query, context, 0, BASELINE_ROWS)
    filtered = grouped_query(runtime, workspace, query, context, 4, FILTERED_ROWS)
    difference = cli(runtime, workspace, "compare", "--left", baseline["artifact_id"], "--right", filtered["artifact_id"])
    require(difference["same_query"] is True and difference["same_dataset"] is True
            and difference["same_bindings"] is False and difference["columns_equal"] is True
            and difference["rows_equal_in_returned_order"] is False and difference["comparison_complete"] is True,
            "The filtered run changed a pin other than the binding, or produced an unexpected comparison.")

    raw_report = regular_bytes(workspace / "inbox" / REPORT)
    old = b"<DataField>total_quantity</DataField>"
    require(raw_report.count(old) == 1, "Expected one quantity field in the fictional report.")
    renamed = raw_report.replace(old, b"<DataField>renamed_quantity</DataField>", 1)
    valid = validate_report(runtime, workspace, context, "matching-fields", raw_report, True)
    invalid = validate_report(runtime, workspace, context, "renamed-field", renamed, False)

    entries = cli(runtime, workspace, "artifacts")["artifacts"]
    items = (baseline, filtered, valid, invalid)
    require(len(entries) == 4 and {row["artifact_id"] for row in entries} == {item["artifact_id"] for item in items},
            "Unexpected number of saved query and validation artifacts.")
    require({p.name for p in (workspace / "snapshots").iterdir()} == {snapshot.name}
            and regular_bytes(snapshot) == before and sha256(before).hexdigest() == context["snapshot_sha256"],
            "The pinned snapshot changed during query or validation.")
    require(not any((workspace / "reports").iterdir()), "Validation produced report output.")
    verify_fixtures(runtime, workspace)
    return context["snapshot_sha256"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbench-dir", type=Path, required=True, help="Prepared public CLI and fictional fixtures")
    args = parser.parse_args()
    source = args.workbench_dir.resolve(strict=True)
    with TemporaryDirectory(prefix="sql-report-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        verify_pins(source, stage=runtime)
        snapshot_sha256 = replay(runtime, scratch / "report-review")
        verify_pins(runtime)
        verify_pins(source)
    require(not scratch.exists(), "Disposable SQLite workspace or runtime was left behind.")
    print(json.dumps({
        "result": "PASS",
        "baseline": dict(minimum=0, rows=BASELINE_ROWS),
        "bound_filter": dict(minimum=4, rows=FILTERED_ROWS, same_query_and_snapshot=True),
        "report_fields": dict(matching_valid=True, renamed_valid=False, rendered=False),
        "fixture_hashes_unchanged": True,
        "snapshot_sha256": snapshot_sha256,
        "snapshot_hash_unchanged": True,
        "disposable_workspace_cleaned": True,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
