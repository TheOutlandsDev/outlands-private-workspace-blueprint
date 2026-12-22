#!/usr/bin/env python3
"""Check exact coverage reports from the pinned public CLI using fictional inputs."""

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
    "slices.py": (4158, "2b4c52b815484f60810ed6c314758abe35f9866f2170529843aef5f2edd71b1f"),
    "dataset_common.py": (1861, "395f316c961e912c6e1ca1cc37c2ec4f899fa7f33a5e3eeb85f4244d61169cee"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2314, "7971d6f5a887b5786262a1375f833a34719c124a91b7fe6bcd23ca545680b1cb"),
}
SHORT_CRITERIA = [
    "CASES_UNASSIGNED", "MEMBERSHIP_REPEATED",
    "MINIMUM_COVERAGE_NOT_MET", "SLICE_MINIMUM_NOT_MET",
]
CASES = ("full-overlap", "short-coverage", "unknown-case")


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
    return dict(input_rows=rows, accepted_records=rows,
                duplicate_rows=0, conflict_rows=0, rejected_rows=0)


def slice_result(identifier, *, normal, restricted, meets_minimum):
    return dict(id=identifier, cases=normal + restricted, minimum_cases=2,
                label_counts={"normal": normal, "restricted-flow": restricted},
                meets_minimum=meets_minimum)


def expected_coverage(case):
    if case == "unknown-case":
        return None, [dict(side="memberships", row=5, code="CASE_UNKNOWN")]
    complete = case == "full-overlap"
    covered_cases = 4 if complete else 3
    criteria = [] if complete else SHORT_CRITERIA
    repeated = [dict(case="bench-c", slice="return-air",
                     membership_ids=["member-c-return", "member-c-return-repeat"])]
    coverage = dict(
        cohort_cases=4, covered_cases=covered_cases,
        covered_fraction=dict(numerator=covered_cases, denominator=4,
                              exact_fraction="1/1" if complete else "3/4"),
        unique_memberships=5 if complete else 4,
        repeated_memberships=[] if complete else repeated,
        overlapping_cases=[dict(case="bench-c", slices=["return-air", "supply-air"])],
        unassigned_cases=[] if complete else ["bench-d"],
        slices=[
            slice_result("return-air", normal=int(complete), restricted=1, meets_minimum=complete),
            slice_result("supply-air", normal=1, restricted=2, meets_minimum=True),
        ],
        failed_criteria=criteria, eligible_for_manual_comparison_review=complete,
    )
    return coverage, [dict(side="coverage", row=0, code=code) for code in criteria]


def expected_report(case, raw):
    coverage, issues = expected_coverage(case)
    pins = dict(cohort_sha256=None, taxonomy_sha256=None, policy_sha256=None)
    if coverage is not None:
        request = json.loads(raw)
        taxonomy = request["taxonomy"]
        taxonomy["labels"].sort()
        pins = dict(
            cohort_sha256=digest(canonical_json(sorted(request["cohort"], key=lambda row: row["id"]))),
            taxonomy_sha256=digest(canonical_json(taxonomy)),
            policy_sha256=digest(canonical_json(request["policy"])),
        )
    return dict(
        format="outlands-evaluation-slice-report-v1",
        status="REVIEW_REQUIRED" if issues else "PASS",
        input_sha256=digest(raw), issues=issues, coverage=coverage,
        counts=dict(cohort=accounted(4), slices=accounted(2), memberships=accounted(5)),
        declarations_independently_verified=False, content_privacy_verified=False,
        execution_authorized=False, target_changes_performed=False,
        artifact_bytes_verified=False, label_truth_verified=False,
        holdout_independence_verified=False, training_performed=False,
        dataset_export_performed=False, **pins,
    )


def replay(source):
    fixture_snapshot = fingerprint(FIXTURES)
    expected_fixtures = {"."} | {f"{case}.json" for case in CASES}
    require(fixture_snapshot.keys() == expected_fixtures, "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="evaluation-slice-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        stage_runtime(source, runtime)
        inputs.mkdir()
        for case in CASES:
            fixture = FIXTURES / f"{case}.json"
            (inputs / fixture.name).write_bytes(fixture.read_bytes())
        scratch_snapshot = fingerprint(scratch)

        for case in CASES:
            fixture = inputs / f"{case}.json"
            raw = fixture.read_bytes()
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "slices.py", "--input", str(fixture)],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixture_snapshot and fingerprint(scratch) == scratch_snapshot,
                    f"{case}: replay files changed.")
            expected = expected_report(case, raw)
            exit_code = 0 if expected["status"] == "PASS" else 1
            require(run.returncode == exit_code and not run.stderr, f"{case}: unexpected exit or stderr.")
            report = json.loads(run.stdout)
            require(canonical_json(report) == canonical_json(expected),
                    f"{case}: checker report differed from the seeded contract.")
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
