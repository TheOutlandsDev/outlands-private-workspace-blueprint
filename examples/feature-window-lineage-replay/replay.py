#!/usr/bin/env python3
"""Replay exact reports from the pinned public feature window lineage checker."""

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
    "features.py": (3431, "e19e692006fdc41c484a9cf25570c090fc1b69bb8f9d895bace0c42e9897cffe"),
    "temporal_core.py": (4920, "7afba2406d09634b5365dde8d040555fe99fccfda91bdc17c8efc53d3299d989"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2053, "5af25460ebc60004ec53a300e0a659d27068b7d8c436fbde539984927fa1d097"),
}
CASES = ("valid-window", "late-reading", "stale-revision")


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


def accepted_count(rows):
    return dict(input_rows=rows, accepted_records=rows, duplicate_rows=0, conflict_rows=0, rejected_rows=0)


def expected_report(case, raw):
    issues = []
    lineage = None
    if case == "valid-window":
        by_id = {row["id"]: row for row in json.loads(raw)["observations"]}
        first = by_id["period-one-corrected"]
        second = by_id["period-two"]
        lineage = [
            dict(
                id="fictional-pressure-window", series="fictional-duct-pressure", origin=3, target=4,
                start=1, end=2, contributors=[
                    dict(id="period-one-corrected", series="fictional-duct-pressure", period=1, revision=2,
                         available_at=3, sha256=first["sha256"]),
                    dict(id="period-two", series="fictional-duct-pressure", period=2, revision=1,
                         available_at=2, sha256=second["sha256"]),
                ],
            ),
        ]
    else:
        code = {
            "late-reading": "CONTRIBUTOR_AVAILABLE_AFTER_ORIGIN",
            "stale-revision": "STALE_OBSERVATION_REVISION",
        }[case]
        issues = [dict(side="features", row=1, code=code)]
    return dict(
        format="outlands-feature-window-lineage-review-v1",
        status="REVIEW_REQUIRED" if issues else "PASS",
        input_sha256=digest(raw),
        counts=dict(observations=accepted_count(3), features=accepted_count(1)),
        issues=issues,
        lineage=lineage,
        availability_authority_verified=False,
        content_privacy_verified=False,
        model_trained=False,
        target_changes_performed=False,
        feature_values_calculated=False,
        cutoff_inclusive=True,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="feature-window-lineage-replay-") as directory:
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
                [sys.executable, "-E", "-s", "-B", "features.py", "--input", str(fixture)],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == scratch_before,
                    f"{case}: replay files changed.")
            expected = expected_report(case, raw)
            exit_code = 0 if case == "valid-window" else 1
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
