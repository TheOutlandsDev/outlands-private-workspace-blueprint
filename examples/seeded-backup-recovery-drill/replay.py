"""Exercise a fictional backup from source preflight through an exact alert check."""
import argparse
from contextlib import closing
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path
import runpy
import shutil
import sqlite3
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def load_example(name):
    return runpy.run_path(str(HERE.parent / name / "replay.py"))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def capture(lab, index, attempt, rows, service, source_gate, sqlite_backup):
    export = lab / f"export-{index}"
    export.mkdir()
    source = export / "ledger.db"
    archive = lab / f"archive-{index}.db"
    with closing(sqlite3.connect(source)) as connection, connection:
        connection.execute("CREATE TABLE ledger(entry TEXT PRIMARY KEY, amount INTEGER NOT NULL)")
        connection.executemany(sqlite_backup["INSERT"], rows)

    fixture_dir = source_gate["FIXTURES"]
    fixture = json.loads((fixture_dir / "seed.json").read_text(encoding="utf-8"))
    marker = fixture["marker"]
    (export / marker["name"]).write_text(marker["text"], encoding="utf-8")
    mountinfo = (fixture_dir / attempt["mountinfo"]).read_text(encoding="utf-8")

    def backup(verified_export):
        uri = (verified_export / source.name).as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=2)) as reader:
            sqlite_backup["online_backup"](reader, archive)

    decision, reason = source_gate["guarded_backup"](mountinfo, fixture["mount"], export, marker, backup)
    written = archive.exists()
    require(written == (decision == "READY"), "Archive creation disagrees with source preflight.")
    capture_result = {"decision": decision, "reason": reason, "archive_written": written}
    if not written:
        return capture_result, None
    return capture_result, ({
        "service": service, "backup_id": attempt["backup_id"], "status": "success",
        "captured_at": attempt["captured_at"], "bytes": archive.stat().st_size, "sha256": digest(archive),
    }, archive)


def restore(lab, captured, rows, completed_at, sqlite_backup):
    backup, archive = captured
    recover = lab / "restored.db"
    require(digest(archive) == backup["sha256"], "Archive bytes differ from the backup receipt.")
    shutil.copyfile(archive, recover)
    restored_digest = digest(recover)
    require(restored_digest == backup["sha256"], "Restore bytes differ from the backup receipt.")
    restored_rows = sqlite_backup["frozen_rows"](recover)
    require(restored_rows == rows, "Restored ledger rows differ from the seed.")
    return ({
        "service": backup["service"], "backup_id": backup["backup_id"], "sha256": restored_digest,
        "completed_at": completed_at, "status": "pass",
    }, {"quick_check": "ok", "rows": len(restored_rows), "total": sum(amount for _, amount in restored_rows)})


def build_tests(lab, seed):
    source_gate = load_example("backup-source-preflight")
    sqlite_backup = load_example("sqlite-wal-backup-consistency")
    receipts = load_example("backup-freshness-restore-evidence")
    alerts = load_example("backup-readiness-alerting")
    service = alerts["SERVICE"]
    timestamp = receipts["utc_timestamp"]
    as_of = timestamp(seed["as_of"])
    max_age = timedelta(hours=seed["max_age_hours"])
    rows = sorted(tuple(row) for row in seed["rows"])
    cases = seed["cases"]
    require(len(cases) == 3 and len({case["name"] for case in cases}) == 3,
            "Expected three distinct drill cases.")

    groups, results = [], {}
    for case in cases:
        name = case["name"]
        case_lab = lab / name
        case_lab.mkdir()
        preflight, captures = [], []
        for index, attempt in enumerate(case["attempts"]):
            result, captured = capture(case_lab, index, attempt, rows, service, source_gate, sqlite_backup)
            preflight.append(result)
            if captured is not None:
                captures.append(captured)
        require(captures, f"{name}: no captured artifact to restore.")
        selected = max(captures, key=lambda item: timestamp(item[0]["captured_at"]))
        completed = as_of - timedelta(hours=1)
        restore_receipt, restore_result = restore(
            case_lab, selected, rows, completed.strftime("%Y-%m-%dT%H:%M:%SZ"), sqlite_backup,
        )
        if case["substitute_restore_id"]:
            restore_receipt["backup_id"] = "different-fictional-artifact"

        evidence = {"service": service, "backup_receipts": [row for row, _ in captures],
                    "restore_receipts": [restore_receipt]}
        verdict = receipts["evaluate"](evidence, as_of, max_age)
        require(verdict["backup_id"] == selected[0]["backup_id"],
                f"{name}: readiness evaluation did not select the restored backup.")
        matched = all(restore_receipt[key] == selected[0][key] for key in ("service", "backup_id", "sha256"))
        observed = {"preflight": preflight, "restore": restore_result, "receipt_matches": matched,
                    "status": verdict["status"], "age_seconds": verdict["age_seconds"]}
        require(observed == case["expected"], f"{name}: observed drill result differs from its seed.")
        expected_alert = case["expected_alert"]
        groups.append(alerts["test_group"](name, verdict["status"], expected_alert))
        results[name] = observed | {"firing_alerts": [] if expected_alert is None else [expected_alert]}
    return alerts, {"rule_files": ["rules.yml"], "evaluation_interval": "1m", "tests": groups}, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--promtool", required=True, type=Path, help="path to a trusted promtool binary")
    args = parser.parse_args()
    try:
        promtool = args.promtool.resolve(strict=True)
        seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="seeded-backup-drill-", dir="/tmp") as scratch:
            lab = Path(scratch)
            alerts, tests, cases = build_tests(lab, seed)
            rules = HERE.parent / "backup-readiness-alerting" / "rules.yml"
            shutil.copyfile(rules, lab / "rules.yml")
            (lab / "replay.test.yml").write_text(json.dumps(tests), encoding="utf-8")
            alerts["run_promtool"](promtool, lab, "check", "rules", "rules.yml")
            alerts["run_promtool"](promtool, lab, "test", "rules", "replay.test.yml")
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, sqlite3.Error, subprocess.TimeoutExpired):
        raise SystemExit("Drill failed while preparing or checking its fictional fixtures.") from None
    print(json.dumps({"result": "PASS", "cases": cases}, indent=2))


if __name__ == "__main__":
    main()
