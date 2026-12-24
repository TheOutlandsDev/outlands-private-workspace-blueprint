#!/usr/bin/env python3
"""Replay fictional telemetry against the pinned public SQLite store."""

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
    "sentinel_monitor/__init__.py": (59, "facd21151125c0b0213d4e44a03273150089ada7cf11cd3e6d25d8d8037b540a"),
    "sentinel_monitor/models.py": (3945, "777d3765805f8999114a87fde46af278bc967e5cb8642cc9cad8a2ed1490577b"),
    "sentinel_monitor/storage.py": (17845, "05bee22cab4155a4c725c44e64a308a9778e1a7c2b584e2b92c17f7c32d28b11"),
}
FIXTURE_NAMES = ("clean-save", "unclean-session", "retention-boundary")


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
                f"Pinned public store file did not match: {name}")
        target = runtime / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


CLEAN_SAMPLE = "2042-02-01T10:05:00+00:00"
UNCLEAN_BOOT = "2042-02-01T11:00:00+00:00"
UNCLEAN_SAMPLE = "2042-02-01T11:05:00+00:00"
EXPIRED = "2041-12-31T23:59:59+00:00"
BOUNDARY = "2042-01-01T00:00:00+00:00"
LATEST = "2042-01-31T00:00:00+00:00"
EXPECTED = {
    "clean-save": dict(
        previous_unclean=False, journal_mode="wal", samples=[[CLEAN_SAMPLE, 96.0]],
        alerts=[[CLEAN_SAMPLE, "critical", "cpu:usage"]],
        session=dict(boot_time="2042-02-01T10:00:00+00:00", last_sample_at=CLEAN_SAMPLE, ended=True, clean_exit=1),
    ),
    "unclean-session": dict(
        first_previous_unclean=False, previous_unclean=True,
        diagnostic=f"Previous Sentinel session did not close cleanly; possible application interruption. Last sample: {UNCLEAN_SAMPLE}",
        first_session=dict(boot_time=UNCLEAN_BOOT, last_sample_at=UNCLEAN_SAMPLE, ended=False, clean_exit=0),
        reopened_session=dict(boot_time=UNCLEAN_BOOT, last_sample_at=None, ended=True, clean_exit=1),
    ),
    "retention-boundary": dict(
        before=dict(samples=[EXPIRED, BOUNDARY], alerts=[EXPIRED, BOUNDARY]),
        after=dict(samples=[BOUNDARY, LATEST], alerts=[BOUNDARY]),
    ),
}


def replay(source):
    fixture_entries = fingerprint(FIXTURES)
    require(fixture_entries.keys() == {"."} | {f"{case}.json" for case in FIXTURE_NAMES},
            "Expected exactly three fictional storage fixtures.")
    reports = {}
    with TemporaryDirectory(prefix="sqlite-telemetry-store-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        databases = scratch / "databases"
        inputs.mkdir()
        databases.mkdir()
        stage_runtime(source, runtime)
        worker = Path(__file__).resolve().with_name("store_samples.py")
        (runtime / worker.name).write_bytes(worker.read_bytes())
        for case in FIXTURE_NAMES:
            name = f"{case}.json"
            (inputs / name).write_bytes((FIXTURES / name).read_bytes())
        immutable = {path: fingerprint(path) for path in (FIXTURES, runtime, inputs)}
        for case in FIXTURE_NAMES:
            database = databases / f"{case}.db"
            require(not database.exists(), f"{case}: expected a new disposable database.")
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", worker.name, case,
                 str(inputs / f"{case}.json"), str(database)],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(run.returncode == 0 and not run.stderr, f"{case}: storage worker failed.")
            require(all(fingerprint(path) == before for path, before in immutable.items()),
                    f"{case}: a fixture, staged input, or store file changed.")
            require(set(scratch.iterdir()) == {runtime, inputs, databases},
                    f"{case}: unexpected scratch artifacts.")
            response = json.loads(run.stdout)
            require(json.dumps(response, sort_keys=True) == json.dumps(EXPECTED[case], sort_keys=True),
                    f"{case}: database or session report differed from the seeded contract.")
            reports[case] = response

    require(not scratch.exists(), "Replay scratch and disposable databases were not removed.")
    return dict(result="PASS", cases=reports, fixtures_unchanged=True,
                staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store-dir", type=Path, required=True,
                        help="Directory containing the pinned public SQLite store files")
    args = parser.parse_args()
    print(json.dumps(replay(args.store_dir), indent=2))


if __name__ == "__main__":
    main()
