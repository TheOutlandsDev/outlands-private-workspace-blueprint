"""Count committed automation inserts in the disposable Mac rehearsal database."""

import argparse
import json
import os
import platform
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

DATA = Path("/app/backend/data")
DB = DATA / "webui.db"
COUNTERS = {
    "automation": "automations_created",
    "automation_run": "automation_runs_recorded",
}
AUDIT_TABLE = "outlands_mac_gate_counts"


def snapshot(connection):
    triggers = set(connection.execute(
        """SELECT name, tbl_name FROM sqlite_master
           WHERE type = 'trigger' AND name IN (?, ?)""",
        tuple(f"{AUDIT_TABLE}_{table}" for table in COUNTERS),
    ))
    if triggers != {(f"{AUDIT_TABLE}_{table}", table) for table in COUNTERS}:
        raise ValueError("Expected rehearsal counters are not armed")
    counts = dict(connection.execute(f"SELECT name, value FROM {AUDIT_TABLE}"))
    if counts.keys() != set(COUNTERS.values()):
        raise ValueError("Unexpected rehearsal counter schema")
    return counts


def observe(database, action):
    mode = "rw" if action == "arm" else "ro"
    with closing(sqlite3.connect(f"{database.as_uri()}?mode={mode}", uri=True, timeout=5)) as connection:
        if action == "arm":
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                for table in COUNTERS:
                    if connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]:
                        raise ValueError("Expected a fresh staging volume with zero existing automations and runs")
                connection.execute(
                    f"CREATE TABLE {AUDIT_TABLE} (name TEXT PRIMARY KEY, value INTEGER NOT NULL)"
                )
                for table, name in COUNTERS.items():
                    connection.execute(f"INSERT INTO {AUDIT_TABLE} VALUES (?, 0)", (name,))
                    connection.execute(
                        f"""CREATE TRIGGER {AUDIT_TABLE}_{table} AFTER INSERT ON {table}
                            BEGIN
                              UPDATE {AUDIT_TABLE} SET value = value + 1 WHERE name = '{name}';
                            END"""
                    )
                return snapshot(connection)
        return snapshot(connection)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("arm", "read"))
    args = parser.parse_args()
    if (
        platform.system() != "Linux"
        or platform.machine() not in {"aarch64", "arm64"}
        or os.environ.get("OUTLANDS_MAC_GATE_COUNTER") != "outlands-macos-devops"
        or os.environ.get("ENABLE_AUTOMATIONS", "").lower() != "false"
        or os.environ.get("DATA_DIR", str(DATA)) != str(DATA)
        or os.environ.get("DATABASE_URL", f"sqlite:///{DB}") != f"sqlite:///{DB}"
        or not DB.is_file()
        or DB.is_symlink()
    ):
        parser.exit(2, "The expected isolated ARM64 staging database was not verified.\n")
    try:
        counts = observe(DB, args.action)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(2, f"Automation counters unavailable: {error}\n")
    print(json.dumps({"utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), **counts}))


if __name__ == "__main__":
    main()
