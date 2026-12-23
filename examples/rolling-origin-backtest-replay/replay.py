#!/usr/bin/env python3
"""Replay exact reports from the pinned public rolling-origin backtest planner."""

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
    "backtests.py": (2227, "a60db09a5032d94dba94ad86f344446462b936d9577dd6d440c8eac7d8c23e75"),
    "temporal_core.py": (4920, "7afba2406d09634b5365dde8d040555fe99fccfda91bdc17c8efc53d3299d989"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2053, "5af25460ebc60004ec53a300e0a659d27068b7d8c436fbde539984927fa1d097"),
}
CASES = ("expanding-history", "capped-history", "grid-too-short")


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


def expected_report(case, raw):
    short = case == "grid-too-short"
    issues = [dict(side="plan", row=0, code="NO_EVALUATION_FOLDS")] if short else []
    plan = None
    if not short:
        training_starts = (0, 2, 4) if case == "capped-history" else (0, 0, 0)
        seeded_folds = ((3, 2, 4, 6), (5, 4, 6, 8), (7, 6, 8, 10))
        plan = [
            dict(
                fold=number, series="fictional-duct-pressure", origin=origin,
                training_start=start, training_end=end, training_points=end - start + 1,
                excluded_gap_points=1, targets=[dict(horizon=1, period=near), dict(horizon=3, period=far)],
            )
            for number, (start, (origin, end, near, far)) in enumerate(zip(training_starts, seeded_folds), 1)
        ]
    return dict(
        format="outlands-rolling-origin-backtest-plan-v1",
        status="REVIEW_REQUIRED" if short else "PASS",
        input_sha256=digest(raw),
        counts=dict(grid_points=6 if short else 11, folds=0 if short else 3, evaluation_pairs=0 if short else 6),
        issues=issues,
        plan=plan,
        grid=dict(start=0, end=5 if short else 10, step=1),
        horizons=[1, 3],
        availability_authority_verified=False,
        content_privacy_verified=False,
        model_trained=False,
        target_changes_performed=False,
        observations_verified=False,
        target_updates_plan_only=True,
        forecasts_generated=False,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="rolling-origin-backtest-replay-") as directory:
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
                [sys.executable, "-E", "-s", "-B", "backtests.py", "--input", str(fixture)],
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
