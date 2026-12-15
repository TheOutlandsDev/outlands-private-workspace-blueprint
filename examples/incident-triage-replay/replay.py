"""Replay a fictional alert queue feeding a disposable SQLite incident ledger."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


SEED = Path(__file__).with_name("seed.json")
CASE_NAMES = ("known_service", "retry_same_alert", "unknown_service")

SCHEMA = """
CREATE TABLE services (
    service_id TEXT PRIMARY KEY NOT NULL
);
CREATE TABLE alerts (
    alert_id TEXT PRIMARY KEY NOT NULL,
    service_id TEXT NOT NULL,
    pending_reason TEXT
);
CREATE TABLE incidents (
    case_id INTEGER PRIMARY KEY,
    alert_id TEXT NOT NULL UNIQUE REFERENCES alerts (alert_id)
);
"""


def create_queue(database, seed):
    with closing(sqlite3.connect(database)) as db, db:
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO services VALUES (?)", ((service,) for service in seed["services"]))
        db.executemany(
            "INSERT INTO alerts (alert_id, service_id) VALUES (?, ?)",
            ((alert["alert_id"], alert["service_id"]) for alert in seed["queue"]),
        )


def triage(database, alert_id):
    # Serialize the lookup and write so two operators can retry the same alert.
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE")
        alert = db.execute(
            """
            SELECT services.service_id, incidents.case_id
            FROM alerts
            LEFT JOIN services USING (service_id)
            LEFT JOIN incidents USING (alert_id)
            WHERE alerts.alert_id = ?
            """,
            (alert_id,),
        ).fetchone()
        if alert is None:
            raise ValueError("The alert is absent from the queue.")
        known_service, case_id = alert
        if case_id is not None:
            return "already_open", case_id
        if known_service is None:
            db.execute(
                "UPDATE alerts SET pending_reason = ? WHERE alert_id = ?",
                ("unknown_service", alert_id),
            )
            return "pending", None

        cursor = db.execute("INSERT INTO incidents (alert_id) VALUES (?)", (alert_id,))
        db.execute(
            "UPDATE alerts SET pending_reason = NULL WHERE alert_id = ? AND pending_reason IS NOT NULL",
            (alert_id,),
        )
        return "opened", cursor.lastrowid


def replay(database, seed):
    steps = seed["steps"]
    if tuple(step["name"] for step in steps) != CASE_NAMES:
        raise ValueError("The fixture must run all three cases in order.")
    create_queue(database, seed)
    results = []
    previous_incidents = []
    with closing(sqlite3.connect(database)) as db:
        for step in steps:
            alert_id = step["alert_id"]
            outcome, case_id = triage(database, alert_id)
            row = db.execute(
                """
                SELECT incidents.case_id, alerts.pending_reason
                FROM alerts LEFT JOIN incidents USING (alert_id)
                WHERE alerts.alert_id = ?
                """,
                (alert_id,),
            ).fetchone()
            if row is None or row[0] != case_id:
                raise ValueError(f"{step['name']}: the queue did not persist the returned case ID.")
            incidents = db.execute("SELECT case_id, alert_id FROM incidents ORDER BY case_id").fetchall()
            expected_incidents = previous_incidents + ([(case_id, alert_id)] if outcome == "opened" else [])
            if incidents != expected_incidents:
                raise ValueError(f"{step['name']}: the incident rows changed unexpectedly.")
            result = {
                "outcome": outcome,
                "case_id": case_id,
                "pending_reason": row[1],
                "incidents_created": len(incidents) - len(previous_incidents),
                "incident_count": len(incidents),
            }
            if result != step["expected"]:
                raise ValueError(f"{step['name']}: received {result!r}.")
            results.append({"case": step["name"], **result})
            previous_incidents = incidents
    return results


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        seed = json.loads(SEED.read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="incident-triage-replay-") as scratch:
            results = replay(Path(scratch) / "triage.sqlite3", seed)
        if Path(scratch).exists():
            raise RuntimeError("The temporary database directory was not removed.")
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, RuntimeError) as error:
        raise SystemExit(f"Incident Triage replay failed: {error}") from None
    print(json.dumps({"result": "PASS", "cases": results, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
