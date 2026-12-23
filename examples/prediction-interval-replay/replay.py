#!/usr/bin/env python3
"""Replay exact reports from the pinned public prediction interval checker."""

import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parent / "fixtures"
PINNED_FILES = {
    "intervals.py": (2480, "ce7aaa115a7676261f476d318977a93ec63b6062c3a88e65de41e15d98e70f9c"),
    "metrics_core.py": (4417, "b514bcedd8eaf67d184a6ff84247d3da768b8141986f897102d465573811d200"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (1914, "841a4905148952c1031f77605870c906b78823a92f57d3b7d275adbe827373e2"),
}
CASES = ("inclusive-endpoints", "outside-both-sides", "reversed-bounds")


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(data):
    return sha256(data).hexdigest()


def canonical_json(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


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
    runtime.mkdir()
    for name, (size, expected_digest) in PINNED_FILES.items():
        path = source / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular public file: {name}")
        with path.open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and digest(data) == expected_digest,
                f"Pinned public checker file did not match: {name}")
        (runtime / name).write_bytes(data)


def row_counts(accepted, rejected=0):
    return dict(input_rows=accepted + rejected, accepted_records=accepted,
                duplicate_rows=0, conflict_rows=0, rejected_rows=rejected)


def ratio(value):
    fraction = Fraction(value)
    return dict(numerator=str(fraction.numerator), denominator=str(fraction.denominator))


def metrics(covered, below, above, mean_outside_distance):
    count = covered + below + above
    coverage = Fraction(covered, count)
    nominal = Fraction(4, 5)
    return dict(count=count, covered=covered, below=below, above=above, coverage=ratio(coverage),
                nominal_coverage=ratio(nominal), coverage_minus_nominal=ratio(coverage - nominal),
                mean_width=ratio(4), mean_outside_distance=ratio(mean_outside_distance))


def expected_report(case, raw):
    invalid = case == "reversed-bounds"
    issues = []
    totals = None
    horizons = []
    if case == "inclusive-endpoints":
        totals = metrics(2, 0, 0, 0)
        horizons = [dict(horizon=horizon, metrics=metrics(1, 0, 0, 0)) for horizon in (1, 3)]
    elif case == "outside-both-sides":
        totals = metrics(0, 1, 1, Fraction(5, 2))
        horizons = [
            dict(horizon=1, metrics=metrics(0, 1, 0, 2)),
            dict(horizon=3, metrics=metrics(0, 0, 1, 3)),
        ]
    else:
        issues = [
            dict(side="forecasts", row=1, code="INTERVAL_ORDER_INVALID"),
            dict(side="outcomes", row=1, code="UNUSED_OUTCOME"),
        ]
    return dict(
        format="outlands-interval-coverage-review-v1",
        status="REVIEW_REQUIRED" if invalid else "PASS",
        input_sha256=digest(raw),
        counts=dict(forecasts=row_counts(1, rejected=1) if invalid else row_counts(2),
                    outcomes=row_counts(2), resolved_pairs=1 if invalid else 2,
                    missing_forecasts=0, pending_forecasts=0, unused_outcomes=int(invalid)),
        issues=issues,
        metrics=totals,
        by_horizon=horizons,
        cohort_complete=not invalid,
        calibration_verified=False,
        independent_coverage_guarantee=False,
        source_authority_verified=False,
        target_changes_performed=False,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="prediction-interval-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        stage_runtime(source, runtime)
        inputs.mkdir()
        for case in CASES:
            fixture = FIXTURES / f"{case}.json"
            (inputs / fixture.name).write_bytes(fixture.read_bytes())
        scratch_before = fingerprint(scratch)

        for case in CASES:
            fixture = inputs / f"{case}.json"
            raw = fixture.read_bytes()
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "intervals.py", "--input", str(fixture)],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == scratch_before,
                    f"{case}: replay files changed.")
            expected = expected_report(case, raw)
            exit_code = 0 if expected["status"] == "PASS" else 1
            require(run.returncode == exit_code and not run.stderr, f"{case}: unexpected exit or stderr.")
            report = json.loads(run.stdout)
            require(canonical_json(report) == canonical_json(expected),
                    f"{case}: checker output differed from the seeded contract.")
            results[case] = {"exit_code": exit_code, "report": report}

    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(result="PASS", cases=results, fixtures_unchanged=True,
                runtime_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-dir", type=Path, required=True,
                        help="Directory containing the pinned public checker files")
    args = parser.parse_args()
    print(json.dumps(replay(args.checker_dir), indent=2))


if __name__ == "__main__":
    main()
