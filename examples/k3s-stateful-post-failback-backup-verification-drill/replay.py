"""Verify a post-failback backup by restoring a fictional SQLite journal."""

from contextlib import closing
from hashlib import sha256
import json
from os import environ
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "current_writer_backup": ("pass", "acknowledged_update_restored", True, 45),
    "former_writer_backup": ("hold", "backup_from_former_writer", False, None),
    "receipt_overstates_checkpoint": ("blocked", "restored_checkpoint_mismatch", True, 44),
}


def file_digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_only(path):
    # The inputs are closed, complete scratch databases with no WAL sidecars.
    return sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True, timeout=2)


def copy_database(source, destination):
    with closing(read_only(source)) as reader, closing(sqlite3.connect(destination, timeout=2)) as target:
        reader.backup(target)


def create_snapshot(path, origin, rows):
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        db.execute("CREATE TABLE source (handoff TEXT, worker TEXT, volume TEXT, generation INTEGER)")
        db.execute("INSERT INTO source VALUES (?, ?, ?, ?)", origin)
        db.execute("CREATE TABLE journal (sequence INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        db.executemany("INSERT INTO journal VALUES (?, ?)", rows)


def review_backup(root, plan, receipt, artifact):
    if receipt["handoff"] != plan["handoff"] or receipt["observer"] != plan["observer"]:
        return "hold", "backup_receipt_scope_mismatch", False, None
    if not plan["acknowledged_at"] <= receipt["captured_at"] <= plan["reviewed_at"]:
        return "hold", "backup_outside_review_window", False, None
    if receipt["writer"] == plan["former_writer"]:
        return "hold", "backup_from_former_writer", False, None
    if receipt["writer"] != plan["current_writer"]:
        return "hold", "backup_writer_unverified", False, None
    if receipt["checkpoint"] != plan["journal"][-1][0]:
        return "hold", "backup_receipt_missing_acknowledged_checkpoint", False, None
    if file_digest(artifact) != receipt["artifact_sha256"]:
        return "blocked", "backup_digest_mismatch", False, None

    restored = root / "restored.sqlite3"
    copy_database(artifact, restored)
    with closing(read_only(restored)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            return "blocked", "restore_integrity_failed", True, None
        origin = db.execute("SELECT handoff, worker, volume, generation FROM source").fetchall()
        rows = db.execute("SELECT sequence, value FROM journal ORDER BY sequence").fetchall()

    checkpoint = rows[-1][0] if rows else None
    if origin != [(plan["handoff"], *plan["current_writer"])]:
        return "blocked", "restored_writer_mismatch", True, checkpoint
    if checkpoint != receipt["checkpoint"]:
        return "blocked", "restored_checkpoint_mismatch", True, checkpoint
    if rows != [tuple(row) for row in plan["journal"]]:
        return "blocked", "restored_journal_mismatch", True, checkpoint
    return "pass", "acknowledged_update_restored", True, checkpoint


def run_case(root, plan, case):
    source = root / "source.sqlite3"
    artifact = root / "backup.sqlite3"
    receipt = dict(case["receipt"])
    origin = (plan["handoff"], *case["snapshot_writer"])
    rows = [row for row in plan["journal"] if row[0] <= case["snapshot_through"]]
    create_snapshot(source, origin, rows)
    source_digest = file_digest(source)
    copy_database(source, artifact)
    receipt["artifact_sha256"] = file_digest(artifact)

    outcome = review_backup(root, plan, receipt, artifact)
    if (root / "restored.sqlite3").exists() is not outcome[2]:
        raise SystemExit("Unexpected disposable restore activity")
    if file_digest(source) != source_digest or file_digest(artifact) != receipt["artifact_sha256"]:
        raise SystemExit("The fixture source or backup changed during verification")
    return outcome


def main():
    original = SEED.read_bytes()
    seed = json.loads(original)
    outcomes = {}
    temporary_parent = Path(environ.get("TMPDIR", "/tmp")).resolve()
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        with TemporaryDirectory(prefix="k3s-post-failback-backup-", dir=temporary_parent) as directory:
            outcomes[name] = run_case(Path(directory), seed["plan"], case)
        if Path(directory).exists():
            raise SystemExit("Disposable backup directory cleanup failed")

    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded outcomes: {outcomes}")
    if SEED.read_bytes() != original:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "cases": [
            {
                "case": name,
                "decision": decision,
                "reason": reason,
                "restore_performed_in_scratch": restored,
                "restored_checkpoint": checkpoint,
            }
            for name, (decision, reason, restored, checkpoint) in outcomes.items()
        ],
        "fixture_sha256": sha256(original).hexdigest(),
        "fixture_hash_unchanged": True,
        "source_and_backup_hashes_unchanged": True,
        "cleanup_verified": True,
        "live_backups": 0,
        "live_restores": 0,
        "live_storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
