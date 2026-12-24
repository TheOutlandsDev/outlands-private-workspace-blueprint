#!/usr/bin/env python3
"""Replay fictional Sentinel thermal observations with pinned public tools."""

import argparse
from contextlib import closing
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parent / "fixtures"
CLOCK_START = datetime(2042, 6, 8, 12, 0, 40, tzinfo=UTC)
PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "sensor_snapshot/__init__.py": (80, "1835c70bf87ae4d406a73259206fa48b2f868dd1e5e02b3a0378f2dc3ee14837"),
    "sensor_snapshot/validator.py": (3825, "7a20550de8668a4e443ee00bef61277ade6957d4f767c5727f249e1d6d1b901e"),
    "sentinel_monitor/__init__.py": (59, "facd21151125c0b0213d4e44a03273150089ada7cf11cd3e6d25d8d8037b540a"),
    "sentinel_monitor/alerts.py": (5205, "33b5516391a17e89b8a2c175f95006b5fa45c345ebec5e68e7cfdfd34c6f4176"),
    "sentinel_monitor/config.py": (2716, "8526c05102b6ec1ad3aa46e6289ef44350bfa1aeb78eb5a75b1c7da92da17c2a"),
    "sentinel_monitor/models.py": (3945, "777d3765805f8999114a87fde46af278bc967e5cb8642cc9cad8a2ed1490577b"),
    "sentinel_monitor/storage.py": (17845, "05bee22cab4155a4c725c44e64a308a9778e1a7c2b584e2b92c17f7c32d28b11"),
}
PACKAGE_KEY = "sensor:fictional-package"
ACCEPTED = "Active: 2 temperature sensor(s), 2 CPU reading(s)"
STALE = "Unavailable: sensor snapshot is stale (21s)"
EXPECTED = {
    "normal": ([ACCEPTED], ["normal"], [0], [42]),
    "overheat-recovery": ([ACCEPTED] * 4, ["normal", "normal", "critical", "normal"], [0, 0, 1, 0], [86, 87, 88, 46]),
    "stale": ([STALE], ["not-evaluated"], [0], []),
}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def fixture_hashes():
    paths = sorted(FIXTURES.iterdir())
    require({p.name for p in paths} == {f"{case}.json" for case in EXPECTED}
            and all(p.is_file() and not p.is_symlink() for p in paths),
            "Expected exactly three regular fictional fixtures.")
    return {path.name: sha256(path.read_bytes()).hexdigest() for path in paths}


def stage_public_source(source, destination):
    for name, (size, digest) in PINNED_FILES.items():
        original = source / name
        require(original.is_file() and not original.is_symlink() and not original.parent.is_symlink(),
                f"Missing regular public dependency: {name}")
        with original.open("rb") as handle:
            content = handle.read(size + 1)
        require(len(content) == size and sha256(content).hexdigest() == digest,
                f"Public dependency differs from its pin: {name}")
        staged = destination / name
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes(content)


def clock(second):
    return CLOCK_START + timedelta(seconds=second)


def sensor_snapshot(frame, now):
    return {
        "schema_version": 1,
        "administrator": True,
        "status": "active",
        "generated": (now - timedelta(seconds=frame["snapshot_age_seconds"])).isoformat(),
        "sensors": [
            {"identifier": "fictional-package", "hardware": "Demo CPU", "sensor_type": "Temperature",
             "name": "Package", "value": frame["package_celsius"]},
            {"identifier": "fictional-core", "hardware": "Demo CPU", "sensor_type": "Temperature",
             "name": "Core 1", "value": 40},
        ],
    }


def read_history(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
        samples = connection.execute("SELECT timestamp FROM samples ORDER BY sample_id").fetchall()
        sensors = connection.execute("""
            SELECT samples.timestamp, identifier, value, unit
            FROM sensor_metrics JOIN samples USING (sample_id)
            ORDER BY samples.sample_id, identifier
        """).fetchall()
        alerts = connection.execute("""
            SELECT timestamp, severity, key, label, value, threshold, unit FROM alerts ORDER BY alert_id
        """).fetchall()
    return samples, sensors, alerts


def run_case(case, database):
    from sensor_snapshot.validator import validate_snapshot
    from sentinel_monitor.alerts import AlertEngine
    from sentinel_monitor.config import DEFAULT_CONFIG
    from sentinel_monitor.models import HardwareSensor, SystemSnapshot
    from sentinel_monitor.storage import SqliteStore

    frames = json.loads((FIXTURES / f"{case}.json").read_bytes())
    statuses, severities, emissions, package_values = EXPECTED[case]
    require(len(frames) == len(statuses), f"{case}: unexpected fixture length.")
    engine = AlertEngine(DEFAULT_CONFIG)
    with closing(SqliteStore(database)) as store:
        for index, frame in enumerate(frames):
            now = clock(frame["second"])
            readings, status = validate_snapshot(sensor_snapshot(frame, now), now=now, maximum_age_seconds=20)
            require(status == statuses[index], f"{case}: unexpected validation status at tick {index}.")
            if not readings:
                require(severities[index] == "not-evaluated" and not engine.states,
                        f"{case}: unexpected missing readings or evaluator activity.")
                continue
            snapshot = SystemSnapshot(
                timestamp=now, cpu_percent=0, per_cpu_percent=[], cpu_frequency_mhz=None,
                memory_total_bytes=0, memory_used_bytes=0, memory_available_bytes=0, memory_percent=0,
                swap_total_bytes=0, swap_used_bytes=0, swap_percent=0, disks=[], disk_read_bps=0,
                disk_write_bps=0, network_receive_bps=0, network_send_bps=0, gpus=[],
                hardware_sensors=[HardwareSensor(**reading) for reading in readings],
                processes=[], uptime_seconds=0,
            )
            events = engine.evaluate(snapshot)
            severity = engine.overall_severity()
            expected_keys = {PACKAGE_KEY} if severities[index] == "critical" else set()
            require(severity == severities[index] and set(engine.active) == expected_keys
                    and [event.key for event in events] == [PACKAGE_KEY] * emissions[index],
                    f"{case}: unexpected active or emitted alert at tick {index}.")
            store.log_snapshot(snapshot, events)

    samples, sensors, alerts = read_history(database)
    timestamps = [clock(second).isoformat() for second in range(len(package_values))]
    expected_sensors = [
        (timestamp, identifier, value, "C")
        for timestamp, package in zip(timestamps, package_values, strict=True)
        for identifier, value in (("fictional-core", 40), ("fictional-package", package))
    ]
    expected_alerts = []
    if case == "overheat-recovery":
        expected_alerts.append((clock(2).isoformat(), "critical", PACKAGE_KEY, "Demo CPU / Package", 88, 85, "°C"))
    require(samples == [(stamp,) for stamp in timestamps] and sensors == expected_sensors
            and alerts == expected_alerts, f"{case}: persisted SQLite rows differed from the seeded results.")
    return dict(validation=statuses, severity=severities, emitted_per_tick=emissions,
                samples=len(samples), sensor_readings=len(sensors), alerts=len(alerts),
                stored_alert_severities=[row[1] for row in alerts], active_alerts_at_end=len(engine.active))


def replay(source):
    before = fixture_hashes()
    with TemporaryDirectory(prefix="sentinel-thermal-drill-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        stage_public_source(source, runtime)
        sys.path.insert(0, str(runtime))
        try:
            reports = {}
            for case in EXPECTED:
                reports[case] = run_case(case, scratch / f"{case}.sqlite3")
                require(fixture_hashes() == before, f"{case}: fixture hashes changed.")
        finally:
            sys.path.remove(str(runtime))
    require(not scratch.exists(), "Temporary runtime, databases or SQLite sidecars remained.")
    return dict(result="PASS", cases=reports, fixtures_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-dir", type=Path, required=True, help="Directory of pinned public dependencies")
    args = parser.parse_args()
    print(json.dumps(replay(args.runtime_dir), indent=2))


if __name__ == "__main__":
    main()
