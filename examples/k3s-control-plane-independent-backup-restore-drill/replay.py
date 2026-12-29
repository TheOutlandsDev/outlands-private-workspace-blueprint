"""Rehearse a standalone restore from fictional portable backup evidence."""

from contextlib import closing
from hashlib import sha256
import json
from os import environ
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
SEED = HERE / "seed.json"
ARCHIVES = {name: HERE / f"backup-{name}.json" for name in ("approved", "foreign")}
IDENTITY = ("artifact", "workload", "lineage", "checkpoint")
EXPECTED = {
    "surviving_copy_verified": ("pass", "checkpoint_restored", 45, 4),
    "independent_manifest_missing": ("hold", "manifest_missing", None, 0),
    "different_workload_lineage": ("blocked", "backup_lineage_mismatch", None, 0),
}


def preflight(plan, archive_bytes, manifest):
    if manifest is None:
        return "hold", "manifest_missing", None
    if (manifest.get("stored_at") != plan["manifest_store"]
            or manifest.get("copied_to") != plan["surviving_copy"]
            or manifest.get("recovery") != plan["recovery"]
            or manifest.get("reviewed_at") != plan["reviewed_at"]):
        return "hold", "manifest_scope_unverified", None
    if (manifest.get("byte_count") != len(archive_bytes)
            or manifest.get("sha256") != sha256(archive_bytes).hexdigest()):
        return "blocked", "backup_manifest_mismatch", None

    archive = json.loads(archive_bytes)
    if any(archive.get(key) != manifest.get(key) for key in IDENTITY):
        return "blocked", "backup_manifest_identity_mismatch", None
    if archive.get("workload") != plan["workload"] or archive.get("lineage") != plan["lineage"]:
        return "blocked", "backup_lineage_mismatch", None
    if archive.get("artifact") != plan["expected_artifact"] or archive.get("checkpoint") != plan["expected_checkpoint"]:
        return "blocked", "backup_checkpoint_unverified", None
    rows = archive.get("rows")
    if rows != plan["expected_rows"]:
        return "blocked", "backup_journal_mismatch", None
    return "ready", "restore_preflight_verified", [tuple(row) for row in rows]


def restore_rows(temporary_parent, rows):
    with TemporaryDirectory(prefix="k3s-independent-restore-", dir=temporary_parent) as directory:
        database = Path(directory) / "restored.sqlite3"
        with closing(sqlite3.connect(database, timeout=2)) as writer, writer:
            writer.execute("CREATE TABLE journal (checkpoint INTEGER PRIMARY KEY, value TEXT NOT NULL)")
            writer.executemany("INSERT INTO journal VALUES (?, ?)", rows)

        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=2)) as reader:
            if reader.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise SystemExit("Disposable restore integrity check failed")
            restored = reader.execute("SELECT checkpoint, value FROM journal ORDER BY checkpoint").fetchall()
            if restored != rows:
                raise SystemExit("Disposable restore rows differ from the verified journal")
    if Path(directory).exists():
        raise SystemExit("Disposable restore cleanup failed")
    return restored[-1][0], len(restored)


def main():
    fixture = SEED.read_bytes()
    seed = json.loads(fixture)
    archives = {name: path.read_bytes() for name, path in ARCHIVES.items()}
    plan = seed["plan"]
    blocked_nodes = {plan["controller"], plan["original_worker"]}
    copy_node = plan["surviving_copy"][0]
    manifest_node = plan["manifest_store"][0]
    if copy_node in blocked_nodes or manifest_node in blocked_nodes or copy_node == manifest_node:
        raise SystemExit("The fixture requires independent, available copy and manifest locations")

    temporary_parent = Path(environ.get("TMPDIR", "/tmp")).resolve()
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        decision, reason, rows = preflight(plan, archives[case["archive"]], seed["manifests"].get(case["manifest"]))
        if decision == "ready":
            checkpoint, row_count = restore_rows(temporary_parent, rows)
            outcomes[name] = "pass", "checkpoint_restored", checkpoint, row_count
        else:
            outcomes[name] = decision, reason, None, 0

    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded restore outcomes: {outcomes}")
    if SEED.read_bytes() != fixture or any(path.read_bytes() != archives[name] for name, path in ARCHIVES.items()):
        raise SystemExit("Fixture or backup bytes changed during replay")

    print(json.dumps({
        "result": "PASS",
        "reviewed_at": plan["reviewed_at"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason,
             "restored_checkpoint": checkpoint, "restored_rows": count}
            for name, (decision, reason, checkpoint, count) in outcomes.items()
        ],
        "fixture_sha256": sha256(fixture).hexdigest(),
        "archive_sha256": {name: sha256(data).hexdigest() for name, data in archives.items()},
        "fixture_hash_unchanged": True,
        "cleanup_verified": True,
        "scratch_restores": sum(checkpoint is not None for _, _, checkpoint, _ in outcomes.values()),
        "live_api_calls": 0,
        "key_reads": 0,
        "live_restores": 0,
        "live_storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
