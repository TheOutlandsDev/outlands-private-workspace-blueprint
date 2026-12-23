#!/usr/bin/env python3
"""Replay exact scores and refusals from the pinned public forecast evaluator."""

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
    "evaluator.py": (4082, "9d0acd6979c01fff64f346dd45926280537b773da4c4a549f7f5b24c294fe224"),
    "ingestion.py": (5495, "d687e10ea4abb2c6cc35c63294df48ebcc6889b37658217f54e09c95e36b7c4b"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "FORMAT.md": (3604, "8090daf352113a5958df2e86a6d25682a5d15c49d8f4fcd0a096e09ebc3d384a"),
}
CASES = ("alternating-series", "missing-period", "conflicting-period")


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


def expected_report(case):
    valid = case == "alternating-series"
    gap = case == "missing-period"
    issues = [dict(record=7, code="RECORD_CONFLICT")] if case == "conflicting-period" else []
    scores = None
    if valid:
        scores = {
            "last": dict(count=4, mae=4.0, rmse=4.0),
            "mean": dict(count=4, mae=2.0, rmse=2.0),
            "seasonal": dict(count=4, mae=0.0, rmse=0.0),
        }
    return dict(
        status="PASS" if valid else "REVIEW_REQUIRED",
        code=None if valid else ("FORECAST_ORDER_OR_GAP" if gap else "BATCH_REVIEW_REQUIRED"),
        ingestion=dict(accepted_records=5 if gap else 6, duplicates=0, issues=issues),
        scores=scores,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.jsonl" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="forecast-baseline-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        stage_runtime(source, runtime)
        adapter = FIXTURES.parent / "score_fixture.py"
        (runtime / adapter.name).write_bytes(adapter.read_bytes())
        inputs.mkdir()
        for case in CASES:
            fixture = FIXTURES / f"{case}.jsonl"
            (inputs / fixture.name).write_bytes(fixture.read_bytes())
        scratch_before = fingerprint(scratch)

        for case in CASES:
            fixture = inputs / f"{case}.jsonl"
            raw = fixture.read_bytes()
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", adapter.name],
                cwd=runtime, input=raw, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == scratch_before,
                    f"{case}: replay files changed.")
            expected = expected_report(case)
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
                        help="Directory containing the pinned public evaluator files")
    args = parser.parse_args()
    print(json.dumps(replay(args.checker_dir), indent=2))


if __name__ == "__main__":
    main()
