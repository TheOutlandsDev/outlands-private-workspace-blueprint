#!/usr/bin/env python3
"""Replay Program Data Hub search, provenance, and rollback with fictional data."""

import argparse
from contextlib import closing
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
    "program_data/__init__.py": (131, "a529cce56306a7f189e3efa21e8cb9d6844bbabe4809e82baf5c8dabb60e76a1"),
    "program_data/__main__.py": (157, "520f27f1961770f39c0035bd14c327288a018ce71abb367a47cbc994d25a7158"),
    "program_data/cli.py": (10287, "2319bac6149ef7acdd1bdee03619ba4c3c7106b5b6a0f6c9224fdd39adce9a2a"),
    "program_data/config.py": (1096, "9964591eed67211bd77e50b4b8add724cc149182265b7b9f4a2e058e5dfd7720"),
    "program_data/database.py": (10824, "1b462a1e29e6e3359fd661b774115dfb20dc9350ce3ccd9211df0547000e98aa"),
    "program_data/ingest/__init__.py": (379, "93c2e788cae32b06448c3a967863fcee247864d6da95441e9e3795ed4a2eda44"),
    "program_data/ingest/common.py": (11565, "e6db05af5878c1adfa28a1a2971f2431b70f56caa766397494aeb19bc3df5766"),
    "program_data/ingest/datasets.py": (6220, "35c5adb18a48e61b04460298b45edb93e2e972f97c74da3cef02d0a1d36d844e"),
    "program_data/ingest/documents.py": (5853, "cc74ab1b6a05370e58dfc257771361f559587530e088166b0ddbf5d120343868"),
    "program_data/ingest/metrics.py": (7957, "4ce3b9f266de7c7a801e70eba43f85e1f0dd06148923a4a4898814ce86e0d7d4"),
    "program_data/ingest/sql_exports.py": (10583, "d0239cba58df97b874927d96c87b74e5dd68ed38f923c138ce1ab9be5ad96140"),
    "program_data/ingest/tabular.py": (5561, "dc6aaf6d803be4f89a9806da806fab5e6d55c74c61c41ce3e780b41cc864affa"),
    "program_data/mes_policy.py": (46410, "c1b1fa6d243c7f4a1ff2e709581e631f12922ee613a666d3ad01ebd29220d446"),
    "program_data/migrations/001_initial.sql": (13642, "db65951eec0b211a7964264a488694093d2a2c385f74daad7076eee5686dcf95"),
    "program_data/migrations/002_sql_snapshot_identity.sql": (529, "39c4978fbccd5fcf408b7e3cb3ba4db696d18e9699fa6d80cc8012505097b1cb"),
    "program_data/migrations/__init__.py": (191, "f9b0ed0db273ab0cf16d6d5aa60bb96641ca189cd34a66bcec53210b95e2f878"),
    "tests/fixtures/sample_dataset.csv": (72, "eadfcef7e377cfe23e3d803f1934e952c92b40208d763611215ee224dfbf091a"),
    "tests/fixtures/sample_document.md": (100, "9a6e9d95983c2c1f33d725f6276ca96f502b4980d377c88ca95453e4e361c414"),
    "tests/fixtures/sample_query.sql": (60, "eef1696f0a129a1938e76a6b95a8567145167e807df55bd8ad847d7c0834319f"),
    "tests/fixtures/sample_sql_export.jsonl": (80, "2d88e768abdfb9057f64858f49aaa1a1c58ab3b832d10ba1e08a8629e7f275b4"),
}
DOCUMENT = "tests/fixtures/sample_document.md"
DATASET = "tests/fixtures/sample_dataset.csv"
SQL_EXPORT = "tests/fixtures/sample_sql_export.jsonl"
QUERY = "tests/fixtures/sample_query.sql"
QUERY_KEY = "fictional-orders"
EXECUTED_AT = "2040-04-10T12:00:00.000Z"
SQL_ROWS = [
    {"order_id": "DEMO-1", "status": "active"},
    {"order_id": "DEMO-2", "status": "queued"},
]
MISSING_KEY_ERROR = "Key column 'missing_key' was not found in the dataset"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def verify_pins(source, stage=None):
    for name, (size, digest) in PINNED_FILES.items():
        path = source / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular Program Data Hub file: {name}")
        with path.open("rb") as reader:
            data = reader.read(size + 1)
        require(len(data) == size and sha256(data).hexdigest() == digest,
                f"Public Program Data Hub file differs from its pin: {name}")
        if stage is not None:
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


def cli(runtime, database, command, *args, expected_error=None):
    run = subprocess.run(
        [sys.executable, "-E", "-s", "-B", "-m", "program_data", "--database", str(database), command, *args],
        cwd=runtime, env={"LC_ALL": "C.UTF-8", "PATH": str(runtime)},
        stdin=subprocess.DEVNULL, capture_output=True, timeout=25,
    )
    if expected_error is not None:
        require(run.returncode == 2 and run.stdout == b"" and run.stderr == f"error: {expected_error}\n".encode(),
                f"Unexpected refusal from {command}.")
        return
    require(run.returncode == 0 and run.stderr == b"", f"Unexpected status from {command}.")
    return json.loads(run.stdout)


def readback(database):
    return sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)


def check_integrity(connection):
    require(connection.execute("PRAGMA quick_check").fetchall() == [("ok",)]
            and connection.execute("PRAGMA foreign_key_check").fetchall() == [],
            "SQLite integrity or foreign-key check failed.")


def initialize(runtime, database):
    state = cli(runtime, database, "init-db")
    require(state["exists"] and state["initialized"] and state["quick_check"] == ["ok"]
            and state["foreign_key_violations"] == 0 and state["counts"]["data_assets"] == 0
            and state["counts"]["ingestion_runs"] == 0
            and [row["version"] for row in state["migrations"]] == [1, 2],
            "Expected a fresh disposable Program Data Hub database.")


def document_search(runtime, database):
    initialize(runtime, database)
    first = cli(runtime, database, "ingest-document", DOCUMENT, "--title", "Fictional observatory")
    repeat = cli(runtime, database, "ingest-document", DOCUMENT, "--title", "Fictional observatory")
    digest = PINNED_FILES[DOCUMENT][1]
    require(first["entity_type"] == repeat["entity_type"] == "document"
            and first["records_read"] == repeat["records_read"] == 1
            and first["records_written"] == 1 and repeat["records_written"] == 0
            and first["deduplicated"] is False and repeat["deduplicated"] is True
            and first["run_id"] != repeat["run_id"]
            and first["asset_id"] == repeat["asset_id"] and first["entity_id"] == repeat["entity_id"],
            "Document retry did not reuse the original asset.")
    hits = cli(runtime, database, "search-documents", "calibration")
    require(len(hits) == 1 and hits[0]["document_id"] == first["entity_id"]
            and hits[0]["title"] == "Fictional observatory" and hits[0]["chunk_index"] == 0
            and "[calibration]" in hits[0]["snippet"].casefold(),
            "FTS5 search did not return the indexed fictional note.")
    with closing(readback(database)) as connection:
        require(connection.execute("SELECT asset_id,content_sha256 FROM data_assets").fetchall()
                == [(first["asset_id"], digest)], "Unexpected document asset or content hash.")
        require(connection.execute("SELECT document_id,extracted_text FROM documents").fetchall()
                == [(first["entity_id"], (runtime / DOCUMENT).read_text(encoding="utf-8"))],
                "Indexed document text differed.")
        require(connection.execute(
            "SELECT run_id,status,input_sha256,records_read,records_written FROM ingestion_runs ORDER BY rowid"
        ).fetchall() == [(first["run_id"], "succeeded", digest, 1, 1), (repeat["run_id"], "succeeded", digest, 1, 0)],
                "Document ingestion and retry receipts differed.")
        check_integrity(connection)


def sql_export_provenance(runtime, database):
    initialize(runtime, database)
    parameters = {"statuses": ["active", "queued"]}
    receipt = cli(
        runtime, database, "ingest-sql-export", SQL_EXPORT,
        "--query-key", QUERY_KEY, "--query-file", QUERY, "--record-key-column", "order_id",
        "--executed-at", EXECUTED_AT, "--parameters-json", canonical(parameters),
    )
    require(receipt["entity_type"] == "sql_execution" and receipt["records_read"] == receipt["records_written"] == 2
            and receipt["deduplicated"] is False, "Expected a fresh two-row SQL export import.")
    query_text = (runtime / QUERY).read_text(encoding="utf-8").strip()
    query_sha = sha256(query_text.encode()).hexdigest()
    with closing(readback(database)) as connection:
        lineage = connection.execute("""
            SELECT q.query_key,v.query_version_id,v.query_text,v.query_sha256,
                   e.execution_id,e.execution_status,e.executed_at,e.row_count,e.parameters_json,
                   a.asset_id,a.content_sha256,r.run_id,r.input_sha256,r.status
            FROM sql_executions AS e
            JOIN sql_query_versions AS v ON v.query_version_id=e.query_version_id AND v.query_id=e.query_id
            JOIN sql_queries AS q ON q.query_id=e.query_id
            JOIN data_assets AS a ON a.asset_id=e.asset_id AND a.run_id=e.run_id
            JOIN ingestion_runs AS r ON r.run_id=e.run_id
        """).fetchall()
        export_sha = PINNED_FILES[SQL_EXPORT][1]
        expected_lineage = (
            QUERY_KEY, receipt["metadata"]["query_version_id"], query_text, query_sha,
            receipt["entity_id"], "imported", EXECUTED_AT, 2, canonical(parameters),
            receipt["asset_id"], export_sha, receipt["run_id"], export_sha, "succeeded",
        )
        require(lineage == [expected_lineage] and connection.execute(
            "SELECT COUNT(*) FROM sql_query_versions"
        ).fetchone() == (1,), "SQL query, version, execution, asset, or source hash differed.")
        rows = connection.execute(
            "SELECT execution_id,row_number,record_key,row_json,row_sha256 FROM sql_result_rows ORDER BY row_number"
        ).fetchall()
        expected_rows = []
        for number, row in enumerate(SQL_ROWS, 1):
            body = canonical(row)
            expected_rows.append((receipt["entity_id"], number, row["order_id"], body, sha256(body.encode()).hexdigest()))
        require(rows == expected_rows, "SQL export row values, hashes, or execution links differed.")
        check_integrity(connection)


def failed_dataset_rollback(runtime, database):
    initialize(runtime, database)
    cli(runtime, database, "ingest-dataset", DATASET, "--key-column", "missing_key",
        expected_error=MISSING_KEY_ERROR)
    with closing(readback(database)) as connection:
        runs = connection.execute("""
            SELECT status,records_read,records_written,input_sha256,error_summary
            FROM ingestion_runs
        """).fetchall()
        require(runs == [("failed", 2, 0, PINNED_FILES[DATASET][1], MISSING_KEY_ERROR)],
                "Expected one failed attempt retaining its source hash and reason.")
        counts = connection.execute("""
            SELECT (SELECT COUNT(*) FROM data_assets),
                   (SELECT COUNT(*) FROM datasets),
                   (SELECT COUNT(*) FROM dataset_rows)
        """).fetchone()
        require(counts == (0, 0, 0), "A failed dataset import left assets, datasets, or rows behind.")
        check_integrity(connection)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hub-dir", type=Path, required=True, help="Prepared public CLI and fictional fixtures")
    source = parser.parse_args().hub_dir.resolve(strict=True)
    with TemporaryDirectory(prefix="program-data-hub-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        verify_pins(source, stage=runtime)
        document_search(runtime, scratch / "document.sqlite3")
        sql_export_provenance(runtime, scratch / "export.sqlite3")
        failed_dataset_rollback(runtime, scratch / "rollback.sqlite3")
        verify_pins(runtime)
        verify_pins(source)
    require(not scratch.exists(), "Disposable SQLite databases or staged runtime were left behind.")
    print(json.dumps({
        "result": "PASS",
        "document_search": dict(hits=1, assets=1, attempts=2, retry_deduplicated=True, highlighted="calibration"),
        "sql_export": dict(rows=2, registered_query_versions=1, exact_provenance_verified=True),
        "failed_dataset": dict(failed_attempts=1, rows_read=2, retained_assets=0, retained_datasets=0, retained_rows=0),
        "fixture_hashes_unchanged": True,
        "disposable_databases_cleaned": True,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
