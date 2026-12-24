#!/usr/bin/env python3
"""Replay fictional sensor snapshots against the pinned public validator."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parent / "fixtures"
PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "sensor_snapshot/__init__.py": (80, "1835c70bf87ae4d406a73259206fa48b2f868dd1e5e02b3a0378f2dc3ee14837"),
    "sensor_snapshot/__main__.py": (2188, "dbd817266ef80d0224d5737c7dc6b395dc8f84078e2bd8e7aff6ac54fa37248d"),
    "sensor_snapshot/validator.py": (3825, "7a20550de8668a4e443ee00bef61277ade6957d4f767c5727f249e1d6d1b901e"),
}
FIXTURE_NAMES = ("fresh-at-limit", "stale-snapshot", "insufficient-cpu-readings")
REFERENCE_TIME = "2042-06-08T12:00:40Z"
MAXIMUM_AGE_SECONDS = 20


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(data):
    return sha256(data).hexdigest()


def fingerprint(root):
    entries = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        is_file = stat.S_ISREG(info.st_mode)
        require(is_file or stat.S_ISDIR(info.st_mode), "Unexpected replay entry type.")
        entries[path.relative_to(root).as_posix()] = (
            info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns,
            digest(path.read_bytes()) if is_file else None,
        )
    return entries


def stage_runtime(source, runtime):
    for name, (size, expected_digest) in PINNED_FILES.items():
        path = source / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular public file: {name}")
        with path.open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and digest(data) == expected_digest,
                f"Pinned public validator file did not match: {name}")
        target = runtime / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def temperature(identifier, hardware, name, value):
    return dict(identifier=identifier, hardware=hardware, sensor_type="Temperature", name=name,
                value=value, unit="C", source="Hardware Sensor Bridge")


EXPECTED = {
    "fresh-at-limit": (0, dict(
        readings=[
            temperature("fictional-cpu-one", "Demo CPU", "Package", 42.0),
            temperature("fictional-cpu-two", "Demo CPU", "Core 1", 48.0),
            temperature("fictional-gpu", "Demo GPU", "Junction", 55.0),
        ],
        status="Active: 3 temperature sensor(s), 2 CPU reading(s)",
    )),
    "stale-snapshot": (1, dict(readings=[], status="Unavailable: sensor snapshot is stale (21s)")),
    "insufficient-cpu-readings": (1, dict(
        readings=[], status="Unavailable: sensor snapshot has fewer than two CPU temperature readings",
    )),
}


def replay(source):
    fixture_entries = fingerprint(FIXTURES)
    require(fixture_entries.keys() == {"."} | {f"{case}.json" for case in FIXTURE_NAMES},
            "Expected exactly three fictional sensor fixtures.")
    raws = {case: (FIXTURES / f"{case}.json").read_bytes() for case in FIXTURE_NAMES}
    fresh, stale, insufficient = (json.loads(raws[case]) for case in FIXTURE_NAMES)
    cpu_one, _, gpu, fan = fresh["sensors"]
    require(fresh["generated"] == "2042-06-08T12:00:20Z", "Unexpected freshness boundary.")
    require(stale == dict(fresh, generated="2042-06-08T12:00:19Z"),
            "The stale fixture must change only the snapshot timestamp.")
    require(insufficient == dict(fresh, sensors=[cpu_one, gpu, fan]),
            "The insufficient fixture must remove only the second CPU reading.")

    reports = {}
    with TemporaryDirectory(prefix="hardware-sensor-snapshot-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        inputs.mkdir()
        stage_runtime(source, runtime)
        for case, raw in raws.items():
            (inputs / f"{case}.json").write_bytes(raw)
        scratch_entries = fingerprint(scratch)
        for case in FIXTURE_NAMES:
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "-m", "sensor_snapshot",
                 "--input", str(inputs / f"{case}.json"), "--now", REFERENCE_TIME,
                 "--max-age-seconds", str(MAXIMUM_AGE_SECONDS)],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixture_entries and fingerprint(scratch) == scratch_entries,
                    f"{case}: a fixture, staged input, or validator file changed.")
            exit_code, expected = EXPECTED[case]
            stdout = (json.dumps(expected, indent=2, allow_nan=False) + "\n").encode("ascii")
            require((run.returncode, run.stdout, run.stderr) == (exit_code, stdout, b""),
                    f"{case}: validator output or exit status differed from the seeded result.")
            reports[case] = dict(exit_code=run.returncode, report=json.loads(run.stdout))

    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(result="PASS", cases=reports, fixtures_unchanged=True,
                staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validator-dir", type=Path, required=True,
                        help="Directory containing the pinned public validator files")
    args = parser.parse_args()
    print(json.dumps(replay(args.validator_dir), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
