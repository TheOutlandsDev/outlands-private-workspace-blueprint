#!/usr/bin/env python3
"""Check exact calibration map comparison reports from the pinned public CLI on fictional declarations."""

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
    "maps.py": (3843, "54d41ae297c8e0bb7c67247f05eb70badf0c9ec057c2973400257cfb5c3cd33f"),
    "probability_core.py": (5330, "692564bdffc9d8adc05bebedab13604a5211adb6c66aa0d6deb978c19bce91c3"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2237, "2c79b7fa8dcb2d6fe5c51dc432590e120049e7320cc8ff229dbea20ae823de71"),
}
CASES = ("equivalent-maps", "valid-midpoint-change", "decreasing-output")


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


def accounted(rows):
    return dict(input_rows=rows, accepted_records=rows, duplicate_rows=0,
                conflict_rows=0, rejected_rows=0)


def expected_report(case, raw):
    request = json.loads(raw)
    changed = case == "valid-midpoint-change"
    decreasing = case == "decreasing-output"
    reference_points = [
        dict(id=identifier, input_probability=probability, output_probability=probability)
        for identifier, probability in (("low", "0"), ("midpoint", "0.5"), ("upper", "0.75"), ("high", "1"))
    ]
    after_points = reference_points.copy()
    if changed or decreasing:
        after_points[1] = dict(after_points[1], output_probability="0.6")
    if decreasing:
        after_points[2] = dict(after_points[2], output_probability="0.4")

    comparison = None
    before_pin, after_pin = None, None
    if decreasing:
        issues = [dict(side="after", row=0, code="MAP_NOT_MONOTONE")]
    else:
        issues = [dict(side="comparison", row=0, code="MAP_CHANGE_REQUIRES_REVIEW")] if changed else []
        comparison = dict(
            changed=changed, version_only=False, points_added=[], points_removed=[],
            points_changed=["midpoint"] if changed else [], model_revision_changed=False,
        )
        before_pin = digest(canonical_json(dict(request["before"], points=reference_points)))
        after_pin = digest(canonical_json(dict(request["after"], points=after_points)))

    return dict(
        format="outlands-calibration-map-report-v1",
        status="REVIEW_REQUIRED" if issues else "PASS",
        input_sha256=digest(raw), issues=issues, assessment=comparison,
        counts=dict(before_points=accounted(4), after_points=accounted(4)),
        map_assessments=dict(
            before=dict(points=reference_points, points_count=4, domain_complete=True, nondecreasing=True),
            after=dict(points=after_points, points_count=4, domain_complete=True, nondecreasing=not decreasing),
        ),
        before_sha256=before_pin, after_sha256=after_pin,
        declarations_independently_verified=False, content_privacy_verified=False,
        execution_authorized=False, target_changes_performed=False,
        probability_interpretation_verified=False, label_truth_verified=False,
        cohort_independence_verified=False, calibration_established=False,
        model_fitted=False, model_updated=False, inference_performed=False,
        artifact_bytes_verified=False, mapping_applied=False,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="calibration-map-contract-replay-") as directory:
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
                [sys.executable, "-E", "-s", "-B", "maps.py", "--input", str(fixture)],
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
