#!/usr/bin/env python3
"""Replay fictional CPU snapshots against the pinned public alert evaluator."""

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
    "sentinel_monitor/alerts.py": (5205, "33b5516391a17e89b8a2c175f95006b5fa45c345ebec5e68e7cfdfd34c6f4176"),
    "sentinel_monitor/config.py": (2716, "8526c05102b6ec1ad3aa46e6289ef44350bfa1aeb78eb5a75b1c7da92da17c2a"),
    "sentinel_monitor/models.py": (3945, "777d3765805f8999114a87fde46af278bc967e5cb8642cc9cad8a2ed1490577b"),
}
FIXTURE_NAMES = ("sustained-spike", "repeat-boundary", "recovery")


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
                f"Pinned public evaluator file did not match: {name}")
        target = runtime / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def expected_sample(elapsed, severity, emitted):
    return dict(
        elapsed_seconds=elapsed, severity=severity, alert_count=int(emitted),
        active_keys=["cpu:usage"] if severity == "critical" else [],
        emitted=[dict(key="cpu:usage", severity="critical")] if emitted else [],
    )


def replay(source):
    fixture_entries = fingerprint(FIXTURES)
    require(fixture_entries.keys() == {"."} | {f"{case}.json" for case in FIXTURE_NAMES},
            "Expected exactly three fictional telemetry fixtures.")
    prefix = [expected_sample(0, "normal", False), expected_sample(1, "normal", False),
              expected_sample(2, "critical", True)]
    expected = {
        "sustained-spike": prefix,
        "repeat-boundary": [*prefix, expected_sample(901, "critical", False),
                            expected_sample(902, "critical", True)],
        "recovery": [*prefix, expected_sample(3, "normal", False)],
    }

    reports = {}
    with TemporaryDirectory(prefix="telemetry-alert-evaluator-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        inputs.mkdir()
        stage_runtime(source, runtime)
        worker = Path(__file__).resolve().with_name("evaluate_samples.py")
        (runtime / worker.name).write_bytes(worker.read_bytes())
        for case in FIXTURE_NAMES:
            name = f"{case}.json"
            (inputs / name).write_bytes((FIXTURES / name).read_bytes())
        scratch_entries = fingerprint(scratch)
        for case in FIXTURE_NAMES:
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", worker.name, str(inputs / f"{case}.json")],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixture_entries and fingerprint(scratch) == scratch_entries,
                    f"{case}: a fixture, staged input, or evaluator file changed.")
            require(run.returncode == 0 and not run.stderr, f"{case}: unexpected exit status or stderr.")
            report = json.loads(run.stdout)
            require(json.dumps(report, sort_keys=True) == json.dumps(expected[case], sort_keys=True),
                    f"{case}: per-sample counts or severities differed from the seeded contract.")
            reports[case] = dict(exit_code=run.returncode, samples=report)

    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(result="PASS", cases=reports, fixtures_unchanged=True,
                staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluator-dir", type=Path, required=True,
                        help="Directory containing the pinned public evaluator files")
    args = parser.parse_args()
    print(json.dumps(replay(args.evaluator_dir), indent=2))


if __name__ == "__main__":
    main()
