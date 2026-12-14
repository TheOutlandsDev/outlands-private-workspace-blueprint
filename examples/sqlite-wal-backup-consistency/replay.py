"""Compare a stale main-file copy with an online backup of a fictional WAL ledger."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from time import monotonic


HERE = Path(__file__).resolve().parent
INSERT = "INSERT INTO ledger VALUES (?, ?)"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def ledger_rows(connection):
    return connection.execute("SELECT entry, amount FROM ledger ORDER BY entry").fetchall()


def frozen_rows(path):
    # Immutable reads are only for completed scratch artifacts, never the writer's source.
    uri = path.as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as connection:
        require(connection.execute("PRAGMA quick_check").fetchall() == [("ok",)],
                "The scratch artifact failed SQLite quick_check.")
        return ledger_rows(connection)


def summarize(rows, committed):
    return {
        "quick_check": "ok",
        "records": len(rows),
        "total": sum(amount for _, amount in rows),
        "matches_committed_rows": rows == committed,
    }


def online_backup(reader, path):
    deadline = monotonic() + 8

    def progress(_status, _remaining, _total):
        require(monotonic() < deadline, "The SQLite backup exceeded the fixture deadline.")

    with closing(sqlite3.connect(path, timeout=2)) as target:
        reader.backup(target, pages=16, progress=progress, sleep=0.05)


def replay(lab, seed):
    source = lab / "source.db"
    baseline_copy = lab / "baseline.db"
    stale_copy = lab / "stale.db"
    backup = lab / "backup.db"
    baseline = sorted(tuple(row) for row in seed["baseline_rows"])
    wal_row = tuple(seed["wal_row"])
    pending = tuple(seed["uncommitted_row"])
    committed = sorted([*baseline, wal_row])

    with closing(sqlite3.connect(source, isolation_level=None, timeout=2)) as writer:
        require(writer.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",),
                "SQLite did not enable WAL for the disposable source.")
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("BEGIN IMMEDIATE")
        writer.execute("CREATE TABLE ledger(entry TEXT PRIMARY KEY, amount INTEGER NOT NULL)")
        writer.executemany(INSERT, baseline)
        writer.execute("COMMIT")
        require(writer.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone() == (0, 0, 0),
                "The fixture baseline did not checkpoint.")
        checkpoint_hash = sha256(source.read_bytes()).digest()
        shutil.copyfile(source, baseline_copy)
        original_rows = frozen_rows(baseline_copy)
        require(original_rows == baseline, "The checkpointed baseline rows did not match.")

        writer.execute(INSERT, wal_row)
        wal = source.with_name(source.name + "-wal")
        require(sha256(source.read_bytes()).digest() == checkpoint_hash and wal.stat().st_size > 0,
                "The committed row was not isolated in the fixture WAL.")
        shutil.copyfile(source, stale_copy)
        stale_rows = frozen_rows(stale_copy)
        require(stale_rows == baseline, "The stale standalone copy did not preserve just the baseline.")

        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=2)) as reader:
            source_rows = ledger_rows(reader)
            require(source_rows == committed, "The WAL-aware reader did not see the committed row.")

            writer.execute("BEGIN IMMEDIATE")
            try:
                writer.execute(INSERT, pending)
                require(writer.in_transaction and ledger_rows(writer) == sorted([*committed, pending]),
                        "The writer did not see its own uncommitted row.")
                require(ledger_rows(reader) == committed,
                        "The backup reader saw an uncommitted row.")
                online_backup(reader, backup)
                require(writer.in_transaction, "The backup unexpectedly ended the writer transaction.")
                require(not any(lab.glob("backup.db-*")), "The backup was not self-contained.")
                backed_up = frozen_rows(backup)
                require(backed_up == committed, "The backup did not preserve exactly the committed rows.")
            finally:
                writer.rollback()

    return {
        "checkpointed_baseline": summarize(original_rows, baseline),
        "stale_main_file_copy": summarize(stale_rows, committed) | {"source_total": sum(amount for _, amount in source_rows)},
        "online_backup": summarize(backed_up, committed) | {
            "writer_transaction_open_during_backup": True,
            "uncommitted_row_present": pending in backed_up,
        },
    }


def main():
    try:
        seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="sqlite-wal-replay-", dir="/tmp") as scratch:
            cases = replay(Path(scratch), seed)
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, sqlite3.Error):
        raise SystemExit("Replay failed while preparing or checking the fictional ledger.") from None
    passed = cases == seed["expected"]
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": cases}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
