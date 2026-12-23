#!/usr/bin/env python3
"""Check exact training selection reports from the pinned public CLI on fictional declarations."""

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
    "selection.py": (4042, "3ece613869f46244c95941ceb5130ed5ccd2f33591cec9038b857ced125ac96f"),
    "dataset_common.py": (1861, "395f316c961e912c6e1ca1cc37c2ec4f899fa7f33a5e3eeb85f4244d61169cee"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2314, "7971d6f5a887b5786262a1375f833a34719c124a91b7fe6bcd23ca545680b1cb"),
}
CASES = ("approved-training-record", "approved-but-excluded", "stale-approval")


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
    approved = case == "approved-training-record"
    excluded = case == "approved-but-excluded"
    stale = case == "stale-approval"
    records = sorted(request["records"], key=lambda row: row["id"])
    taxonomy = request["taxonomy"]
    taxonomy["labels"].sort()
    policy = request["policy"]
    policy["allowed_labels"].sort()
    assessment = None
    if stale:
        issues = [dict(side="approvals", row=1, code="RECORD_SNAPSHOT_MISMATCH")]
    else:
        failures = ["RECORD_EXCLUDED"] if excluded else []
        issues = [dict(side="selections", row=0, code=code) for code in failures]
        assessment = dict(
            selections=[dict(record="sample-a", eligible=approved, failed_criteria=failures)],
            selected_records=1, eligible_records=int(approved),
            eligible_for_manual_export_review=approved,
        )

    return dict(
        format="outlands-training-selection-report-v1",
        status="REVIEW_REQUIRED" if issues else "PASS",
        input_sha256=digest(raw), issues=issues, assessment=assessment,
        counts=dict(records=accounted(2), approvals=accounted(1),
                    exclusions=accounted(int(excluded)), selections=accounted(1)),
        records_sha256=None if stale else digest(canonical_json(records)),
        taxonomy_sha256=None if stale else digest(canonical_json(taxonomy)),
        policy_sha256=None if stale else digest(canonical_json(policy)),
        selected_records_sha256=digest(canonical_json([records[0]])) if approved else None,
        declarations_independently_verified=False, content_privacy_verified=False,
        execution_authorized=False, target_changes_performed=False,
        artifact_bytes_verified=False, label_truth_verified=False,
        holdout_independence_verified=False, training_performed=False,
        dataset_export_performed=False,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="training-selection-replay-") as directory:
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
                [sys.executable, "-E", "-s", "-B", "selection.py", "--input", str(fixture)],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == scratch_before,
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
