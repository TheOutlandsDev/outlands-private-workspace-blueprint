#!/usr/bin/env python3
"""Replay fictional chart series against the pinned public statistics helpers."""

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
    "sentinel_monitor/__init__.py": (66, "2cf01942d086583f48f692470616f50457f29800ec77579892eceb78ff207ddd"),
    "sentinel_monitor/charting.py": (2079, "652da67a72d6f8eeb380691088036a8df80f487f4585eae0a511f762c1992790"),
}
FIXTURE_NAMES = ("mixed-readings", "no-usable-readings", "axis-headroom")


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
                f"Pinned public chart helper file did not match: {name}")
        target = runtime / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


EXPECTED = {
    "mixed-readings": {"mixed": dict(
        statistics=dict(minimum=0.0, average=20.0, p95=38.0, maximum=40.0),
        median=20.0, axis_ceiling=50.0,
    )},
    "no-usable-readings": {"unavailable": dict(statistics=None, median=None, axis_ceiling=1.0)},
    "axis-headroom": {
        "lower-peak": dict(statistics=dict(minimum=0.0, average=22.5, p95=42.75, maximum=45.0),
                           median=22.5, axis_ceiling=50.0),
        "higher-peak": dict(statistics=dict(minimum=0.0, average=24.5, p95=46.55, maximum=49.0),
                            median=24.5, axis_ceiling=100.0),
    },
}


def replay(source):
    fixture_entries = fingerprint(FIXTURES)
    require(fixture_entries.keys() == {"."} | {f"{case}.json" for case in FIXTURE_NAMES},
            "Expected exactly three fictional chart fixtures.")
    reports = {}
    with TemporaryDirectory(prefix="telemetry-chart-statistics-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        inputs.mkdir()
        stage_runtime(source, runtime)
        worker = Path(__file__).resolve().with_name("summarize_samples.py")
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
            require(run.returncode == 0 and not run.stderr, f"{case}: chart worker failed.")
            require(fingerprint(FIXTURES) == fixture_entries and fingerprint(scratch) == scratch_entries,
                    f"{case}: a fixture, staged input, or chart helper file changed.")
            report = json.loads(run.stdout)
            require(json.dumps(report, sort_keys=True) == json.dumps(EXPECTED[case], sort_keys=True),
                    f"{case}: chart statistics or axis ceiling differed from the seeded contract.")
            reports[case] = report

    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(result="PASS", cases=reports, fixtures_unchanged=True,
                staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chart-dir", type=Path, required=True,
                        help="Directory containing the pinned public chart helper files")
    args = parser.parse_args()
    print(json.dumps(replay(args.chart_dir), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
