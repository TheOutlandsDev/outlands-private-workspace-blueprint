"""Exercise the public store with one disposable database per fictional case."""

from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import sys

from sentinel_monitor.models import AlertEvent, SystemSnapshot
from sentinel_monitor.storage import SqliteStore


def save_sample(store, row):
    timestamp = datetime.fromisoformat(row["timestamp"])
    cpu = row["cpu_percent"]
    snapshot = SystemSnapshot(
        timestamp=timestamp, cpu_percent=cpu, per_cpu_percent=[cpu], cpu_frequency_mhz=None,
        memory_total_bytes=100, memory_used_bytes=20, memory_available_bytes=80, memory_percent=20.0,
        swap_total_bytes=0, swap_used_bytes=0, swap_percent=0.0, disks=[], disk_read_bps=0.0,
        disk_write_bps=0.0, network_receive_bps=0.0, network_send_bps=0.0, gpus=[],
        hardware_sensors=[], processes=[], uptime_seconds=0.0,
    )
    alerts = []
    if row["alert"]:
        alerts.append(AlertEvent(
            timestamp=timestamp, severity="critical", key="cpu:usage", label="CPU usage",
            value=cpu, threshold=95.0, unit="%", message="Fictional CPU threshold crossed.",
        ))
    store.log_snapshot(snapshot, alerts)


def write_session(database, fixture, *, clean_exit, samples):
    store = SqliteStore(database)
    try:
        diagnostic = store.start_session(datetime.fromisoformat(fixture["boot_time"]))
        for row in samples:
            save_sample(store, row)
    except BaseException:
        store.close(clean_exit=False)
        raise
    else:
        store.close(clean_exit=clean_exit)
    return diagnostic


def inspect_session(connection, session_id):
    boot, last, ended, clean = connection.execute(
        "SELECT boot_time, last_sample_at, ended_at, clean_exit FROM sessions WHERE session_id=?",
        (session_id,),
    ).fetchone()
    return dict(boot_time=boot, last_sample_at=last, ended=ended is not None, clean_exit=clean)


def clean_save(database, fixture):
    diagnostic = write_session(database, fixture, clean_exit=True, samples=fixture["samples"])
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        return dict(
            previous_unclean=diagnostic.previous_unclean,
            journal_mode=connection.execute("PRAGMA journal_mode").fetchone()[0],
            samples=connection.execute("SELECT timestamp, cpu_percent FROM samples ORDER BY timestamp").fetchall(),
            alerts=connection.execute("SELECT timestamp, severity, key FROM alerts ORDER BY timestamp").fetchall(),
            session=inspect_session(connection, diagnostic.session_id),
        )


def unclean_session(database, fixture):
    first = write_session(database, fixture, clean_exit=False, samples=fixture["samples"])
    second = write_session(database, fixture, clean_exit=True, samples=[])
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        return dict(
            first_previous_unclean=first.previous_unclean, previous_unclean=second.previous_unclean,
            diagnostic=second.message, first_session=inspect_session(connection, first.session_id),
            reopened_session=inspect_session(connection, second.session_id),
        )


def retained_rows(database):
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        return dict(
            samples=[row[0] for row in connection.execute("SELECT timestamp FROM samples ORDER BY timestamp")],
            alerts=[row[0] for row in connection.execute("SELECT timestamp FROM alerts ORDER BY timestamp")],
        )


def retention_boundary(database, fixture):
    before_cutoff, at_cutoff, latest = fixture["samples"]
    store = SqliteStore(database, retention_days=fixture["retention_days"])
    try:
        save_sample(store, before_cutoff)
        save_sample(store, at_cutoff)
        before = retained_rows(database)
        save_sample(store, latest)
    finally:
        store.close()
    return dict(before=before, after=retained_rows(database))


if __name__ == "__main__":
    case, fixture_path, database_path = sys.argv[1:]
    fixture = json.loads(Path(fixture_path).read_bytes())
    database = Path(database_path)
    handlers = {
        "clean-save": clean_save,
        "unclean-session": unclean_session,
        "retention-boundary": retention_boundary,
    }
    print(json.dumps(handlers[case](database, fixture), indent=2))
