#!/usr/bin/env python3
"""Run the pinned crash telemetry CLI on three fictional SQLite exports."""

import argparse
from contextlib import closing
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parent / "fixtures"
JSON_INPUTS = ("sensors.json", "thermal-guard.json", "quarantine.json")
REFERENCE_UTC = "2042-06-08T12:03:00+00:00"
CASES = ("fresh-at-limit", "stale-readable", "unsafe-export")
PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "crash_telemetry/__init__.py": (57, "6d26df1718596122a35383728f01b6b764bda1577ec3ba29dc716bac7861f857"),
    "crash_telemetry/__main__.py": (1469, "906c20e280ccab88f2e0c78cae6312d0a964347c6e045678a03cf5d0120f34e6"),
    "crash_telemetry/report.py": (10546, "db12d461b8155d0e00c6629cc80fcbc3575de4106bc25417198c968ddd8554f6"),
}
WAL_REFUSAL = "snapshot database: expected a closed rollback-journal SQLite file"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def fingerprint(root):
    records = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        regular = stat.S_ISREG(info.st_mode)
        require(regular or stat.S_ISDIR(info.st_mode), "Unexpected entry type in replay.")
        digest = sha256(path.read_bytes()).hexdigest() if regular else None
        records[path.relative_to(root).as_posix()] = (info.st_mode, info.st_mtime_ns, digest)
    return records


def stage_runtime(source, destination):
    for name, (size, digest) in PINNED_FILES.items():
        original = source / name
        require(stat.S_ISREG(original.lstat().st_mode), f"Expected a regular report file: {name}")
        with original.open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and sha256(data).hexdigest() == digest,
                f"Public report file differs from its pin: {name}")
        staged = destination / name
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes(data)


def stage_case(case, inputs, rows):
    inputs.mkdir()
    for name in JSON_INPUTS:
        (inputs / name).write_bytes((FIXTURES / name).read_bytes())

    stored = []
    latest_id = max(row["id"] for row in rows)
    for row in rows:
        captured_at = row["captured_at"]
        if case == "stale-readable" and row["id"] == latest_id:
            captured_at = (datetime.fromisoformat(captured_at) - timedelta(seconds=1)).isoformat()
        stored.append((row["id"], captured_at, json.dumps(row["payload"])))

    with closing(sqlite3.connect(inputs / "snapshots.db")) as database:
        mode = database.execute("PRAGMA journal_mode=DELETE").fetchone()
        require(mode == ("delete",), "Expected a rollback-journal SQLite export.")
        database.execute("CREATE TABLE snapshots (id INTEGER PRIMARY KEY, captured_at TEXT, payload_json TEXT)")
        database.executemany("INSERT INTO snapshots VALUES (?, ?, ?)", stored)
        database.commit()
    if case == "unsafe-export":
        (inputs / "snapshots.db-wal").write_bytes(b"Fictional sidecar presence marker\n")


def expected_gpu(index, label, name, temperature, counter):
    return dict(index=index, uuid=f"GPU-FICTIONAL-{label}", name=name, temperature_c=temperature,
                utilization_percent=None, memory_used_mb=None, power_draw_w=None, pci_bus_id=None,
                driver_version=None, driver_model_current=None, pcie_replays_since_reset=counter)


def expected_report(case):
    readable = case != "unsafe-export"
    fresh = case == "fresh-at-limit"
    captured = "2042-06-08T12:00:00+00:00" if fresh else "2042-06-08T11:59:59+00:00"
    age = 180.0 if fresh else 181.0
    readings = [
        expected_gpu(0, "ALDER", "Fictional GPU Alder", 43, 0),
        expected_gpu(1, "BIRCH", "Fictional GPU Birch", 39, None),
    ] if readable else []
    return {
        "schema_version": 1,
        "generated_utc": REFERENCE_UTC,
        "source": "saved telemetry snapshots and JSON records",
        "cac_snapshot": {
            "captured_utc": captured if readable else None,
            "age_seconds": age if readable else None,
            "fresh": fresh,
            "overall_status": "warning" if readable else None,
            "server_summary": {"healthy": 2, "down": 1} if readable else None,
        },
        "system": {
            "cpu_percent": 22 if readable else None,
            "memory_percent": 38 if readable else None,
            "disk_read_bps": None, "disk_write_bps": None,
            "network_receive_bps": None, "network_send_bps": None,
            "uptime_seconds": 420 if readable else None,
        },
        "temperatures": {
            "sensor_generated": "2042-06-08T12:02:55Z",
            "cpu_reading_count": 2,
            "maximum_cpu_temperature_c": 52.0,
            "cpu_packages": [{"hardware": "Fictional CPU Cedar", "value_c": 52}],
            "maximum_storage_temperature_c": 34.0,
        },
        "gpus": {"count": len(readings), "maximum_temperature_c": 43.0 if readable else None, "items": readings},
        "thermal_guard": {
            "status": "armed", "updated_at": "2042-06-08T12:02:55Z", "maximum_temperature_c": 52,
            "consecutive_high_samples": 0, "consecutive_sensor_failures": 0,
        },
        "hardware_quarantine": {
            "latched": False, "last_evaluated_utc": "2042-06-08T12:02:56Z", "task_registered": False, "reasons": [],
        },
        "errors": [] if readable else [WAL_REFUSAL],
    }


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    require(fixtures_before.keys() == {".", "snapshots.json", *JSON_INPUTS},
            "Expected exactly four fictional fixture files.")
    rows = json.loads((FIXTURES / "snapshots.json").read_bytes())
    reports = {}

    with TemporaryDirectory(prefix="crash-telemetry-report-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        stage_runtime(source, runtime)
        for case in CASES:
            stage_case(case, scratch / case, rows)
        staged_before = fingerprint(scratch)

        for case in CASES:
            inputs = scratch / case
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "-m", "crash_telemetry", "--now-utc", REFERENCE_UTC,
                 "--database", str(inputs / "snapshots.db"), "--sensors", str(inputs / "sensors.json"),
                 "--thermal-guard", str(inputs / "thermal-guard.json"), "--quarantine", str(inputs / "quarantine.json")],
                cwd=runtime, env={"LC_ALL": "C.UTF-8", "PATH": str(inputs)},
                stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == staged_before,
                    f"{case}: a fixture, SQLite file, sidecar, or staged CLI file changed.")
            expected = (json.dumps(expected_report(case), indent=2, allow_nan=False) + "\n").encode("ascii")
            exit_code = 1 if case == "unsafe-export" else 0
            require((run.returncode, run.stdout, run.stderr) == (exit_code, expected, b""),
                    f"{case}: report or exit code differed from the seeded result.")
            reports[case] = dict(exit_code=run.returncode, report=json.loads(run.stdout))

    require(not scratch.exists(), "Temporary report, database, or sidecar staging was not removed.")
    return dict(result="PASS", reference_utc=REFERENCE_UTC, cases=reports,
                fixtures_unchanged=True, staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", type=Path, required=True, help="Directory of pinned public CLI files")
    args = parser.parse_args()
    print(json.dumps(replay(args.report_dir), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
