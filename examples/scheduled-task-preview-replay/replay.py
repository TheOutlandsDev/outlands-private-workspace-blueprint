#!/usr/bin/env python3
"""Replay fictional saved tasks against the pinned public preview CLI."""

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
    "scheduled_task_preview/__init__.py": (114, "5c548329557c128c6822161fd90d0c68ebccccbbf32afbba5113ed8d3faccda4"),
    "scheduled_task_preview/__main__.py": (1959, "a58f9e5de1412f47804dcd8b5a9fed51d2c34693a0c32c6d9e640a306c00ff04"),
    "scheduled_task_preview/preview.py": (6245, "737f80e1188b6c3346aaa8f1709266f56d1fdf0484cc615f368319a6c7eb9f1b"),
}
FIXTURE_NAMES = ("midnight-rollover", "running-maintenance", "missing-timezone")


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
                f"Pinned public preview file did not match: {name}")
        target = runtime / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


EXPECTED_REPORTS = {
    "midnight-rollover": {
        "runtime_status": "online",
        "next_action": "No action required.",
        "schedule": "Lantern Restart Jan 2 12:10 AM (warnings Jan 1 11:55 PM)",
    },
    "running-maintenance": {
        "runtime_status": "maintenance",
        "next_action": "No outage: a scheduled controller is running; allow its bounded restart window.",
        "schedule": "Lantern Restart: RUNNING",
    },
}
OFFSET_ERROR = "error: next_run must be an ISO 8601 timestamp with a UTC offset\n"


def verify_output(case, run):
    if case == "missing-timezone":
        require((run.returncode, run.stdout, run.stderr) == (2, b"", OFFSET_ERROR.encode("ascii")),
                f"{case}: expected exit 2, empty stdout, and the exact offset diagnostic.")
        return dict(exit_code=2, stdout="", stderr=OFFSET_ERROR)

    report = EXPECTED_REPORTS[case]
    stdout = json.dumps(report, indent=2) + "\n"
    require((run.returncode, run.stdout, run.stderr) == (0, stdout.encode("ascii"), b""),
            f"{case}: the exit code or exact preview output did not match.")
    return dict(exit_code=0, stdout=stdout, stderr="", report=report)


def replay(source):
    fixture_entries = fingerprint(FIXTURES)
    require(fixture_entries.keys() == {"."} | {f"{case}.json" for case in FIXTURE_NAMES},
            "Expected exactly three fictional task fixtures.")
    reports = {}
    with TemporaryDirectory(prefix="scheduled-task-preview-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        inputs.mkdir()
        stage_runtime(source, runtime)
        for case in FIXTURE_NAMES:
            name = f"{case}.json"
            (inputs / name).write_bytes((FIXTURES / name).read_bytes())
        scratch_entries = fingerprint(scratch)
        for case in FIXTURE_NAMES:
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "-m", "scheduled_task_preview",
                 "--input", str(inputs / f"{case}.json"), "--display-offset=-04:00"],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixture_entries and fingerprint(scratch) == scratch_entries,
                    f"{case}: a fixture, staged input, or preview file changed.")
            reports[case] = verify_output(case, run)

    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(result="PASS", cases=reports, fixtures_unchanged=True,
                staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview-dir", type=Path, required=True,
                        help="Directory containing the pinned public preview files")
    args = parser.parse_args()
    print(json.dumps(replay(args.preview_dir), indent=2))


if __name__ == "__main__":
    main()
