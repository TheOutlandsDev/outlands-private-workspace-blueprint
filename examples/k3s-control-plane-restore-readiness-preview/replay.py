#!/usr/bin/env python3
"""Restore a fictional K3s inventory and review worker evidence offline."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parent
CASE_IDS = (
    "verified_restore_and_workers",
    "corrupted_backup_rejected",
    "restored_inventory_incomplete_worker_evidence",
)


def restore_inventory(backup, destination):
    snapshot = json.loads(backup)
    with closing(sqlite3.connect(destination)) as writer:
        writer.execute("CREATE TABLE fleet (id TEXT PRIMARY KEY NOT NULL)")
        writer.execute("CREATE TABLE inventory (id TEXT PRIMARY KEY NOT NULL, role TEXT NOT NULL)")
        writer.execute("INSERT INTO fleet VALUES (?)", (snapshot["fleet_id"],))
        writer.executemany("INSERT INTO inventory VALUES (?, ?)", snapshot["inventory"])
        writer.commit()

    uri = destination.as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as reader:
        if reader.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("The restored inventory failed SQLite integrity verification.")
        fleet, = reader.execute("SELECT id FROM fleet").fetchall()
        rows = reader.execute("SELECT id, role FROM inventory ORDER BY id").fetchall()
    return {"fleet_id": fleet[0], "inventory": [list(row) for row in rows]}


def worker_verified(observation, fleet_id, restored_at, evaluated_at, max_age):
    observed_at = observation.get("observed_at")
    return (
        observation.get("fleet_id") == fleet_id
        and observation.get("ready") is True
        and type(observed_at) is int
        and restored_at < observed_at <= evaluated_at
        and evaluated_at - observed_at <= max_age
    )


def assess(seed, case, backup, destination):
    candidate = backup + b"\x00" if case["corrupt_backup"] else backup
    hash_matches = sha256(candidate).hexdigest() == seed["expected_backup_sha256"]
    inventory_matches = None
    row_count = 0
    pending = None

    if not hash_matches:
        decision, reason = "rejected", "backup_hash_mismatch"
    else:
        restored = restore_inventory(candidate, destination)
        inventory_matches = restored == seed["expected_inventory"]
        row_count = len(restored["inventory"])
        if not inventory_matches:
            decision, reason = "rejected", "restored_inventory_mismatch"
        else:
            observations = case["observations"]
            pending = [
                node_id for node_id, role in restored["inventory"]
                if role == "worker" and not worker_verified(
                    observations.get(node_id, {}),
                    restored["fleet_id"],
                    seed["restore_completed_at"],
                    seed["evaluated_at"],
                    seed["max_evidence_age_seconds"],
                )
            ]
            if pending:
                decision, reason = "hold", "worker_evidence_incomplete_after_restore"
            else:
                decision, reason = "ready_for_review", "restore_and_worker_evidence_verified"

    return {
        "decision": decision,
        "reason": reason,
        "backup_hash_matches": hash_matches,
        "restore_created": destination.is_file(),
        "restored_inventory_matches": inventory_matches,
        "restored_inventory_rows": row_count,
        "workers_pending": pending,
    }


def replay(seed, backup, scratch):
    restored_at = seed["restore_completed_at"]
    evaluated_at = seed["evaluated_at"]
    max_age = seed["max_evidence_age_seconds"]
    if (any(type(value) is not int for value in (restored_at, evaluated_at, max_age))
            or not 0 <= restored_at <= evaluated_at or max_age < 0):
        raise ValueError("Expected a fixed clock, a restore time, and a freshness limit.")
    roles = sorted(role for _, role in seed["expected_inventory"]["inventory"])
    if roles != ["control-plane", "worker", "worker"]:
        raise ValueError("Expected one fictional control plane and two workers.")
    if tuple(case["id"] for case in seed["cases"]) != CASE_IDS:
        raise ValueError("Expected the three seeded restore cases in order.")

    results = []
    for case in seed["cases"]:
        database = scratch / (case["id"] + ".sqlite3")
        report = assess(seed, case, backup, database)
        if report != case["expected"]:
            raise ValueError(f"Unexpected result for {case['id']}.")
        results.append({"id": case["id"], **report})
    return results


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    seed_path = FIXTURES / "seed.json"
    backup_path = FIXTURES / "inventory-backup.json"
    try:
        seed_bytes = seed_path.read_bytes()
        backup = backup_path.read_bytes()
        seed = json.loads(seed_bytes)
        hashes = {seed_path.name: sha256(seed_bytes).hexdigest(),
                  backup_path.name: sha256(backup).hexdigest()}
        with TemporaryDirectory(prefix="k3s-restore-readiness-") as directory:
            scratch = Path(directory).resolve()
            cases = replay(seed, backup, scratch)
        if scratch.exists():
            raise ValueError("The temporary restore directory still exists.")
        if any(sha256((FIXTURES / name).read_bytes()).hexdigest() != digest
               for name, digest in hashes.items()):
            raise ValueError("A fixture SHA-256 changed during replay.")
    except (OSError, KeyError, TypeError, ValueError, sqlite3.Error) as error:
        print(f"K3s control-plane restore readiness preview failed: {error}", file=sys.stderr)
        return 1

    print(json.dumps({
        "result": "PASS",
        "mode": "advisory",
        "evaluated_at": seed["evaluated_at"],
        "cluster_writes": 0,
        "fixture_sha256": hashes,
        "fixture_hashes_unchanged": True,
        "scratch_cleanup": True,
        "cases": cases,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
