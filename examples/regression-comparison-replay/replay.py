#!/usr/bin/env python3
"""Replay exact reports from the pinned public regression comparison reporter."""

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
    "regressions.py": (2147, "f5534bf43929e91ff4a78754f712f53c8f46a417725a47fe81a835d3285e475c"),
    "test_core.py": (5969, "670368c214808460d5a60b229e277be40184e41216bc89187b1e1ffa811db543"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2317, "b9f616ed9989e99e89be24787781c368c91594439000f9ac89636b31a01187c9"),
}
CASES = ("unchanged-match", "output-regression", "changed-contract")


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
    fixture = json.loads(raw)
    unchanged = case == "unchanged-match"
    mismatch = case == "output-regression"
    state = {
        "unchanged-match": "unchanged_match",
        "output-regression": "regression",
        "changed-contract": "incomparable_contract",
    }[case]
    classifications = (
        "added", "removed", "incomparable_contract", "incomplete_comparison",
        "unchanged_match", "regression", "improvement", "persisting_mismatch",
    )
    issues = [] if unchanged else [dict(side="comparison", row=0, code=state.upper())]
    case_id = "fictional-pressure-check"
    comparison = dict(id=case_id, state=state)
    counts = {}
    pins = {}
    for side in ("baseline", "candidate"):
        bundle = fixture[side]
        matched = side == "baseline" or not mismatch
        comparison[side] = dict(id=case_id, case_sha256=digest(canonical_json(bundle["cases"][0])),
                                result_id=f"{side}-result", state="completed", output_complete=True,
                                matched=matched, failed_criteria=[] if matched else ["EXPECTED_RESULT_MISMATCH"])
        for group in ("cases", "expectations", "results"):
            counts[f"{side}_{group}"] = dict(input_rows=1, accepted_records=1, duplicate_rows=0,
                                            conflict_rows=0, rejected_rows=0)
        for group in ("cases", "expectations", "results", "run"):
            pins[f"{side}_{group}_sha256"] = digest(canonical_json(bundle[group]))
    report_format = "outlands-regression-comparison-report-v1"
    scope = digest(canonical_json(dict(format=report_format, **pins))) if unchanged else None
    return dict(
        format=report_format, status="PASS" if unchanged else "REVIEW_REQUIRED",
        input_sha256=digest(raw), counts=counts, issues=issues,
        assessment=dict(cases=[comparison], classification_counts={key: int(state == key) for key in classifications},
                        no_declared_regressions_or_gaps=unchanged),
        qualified_scope_sha256=scope,
        declarations_independently_verified=False, content_privacy_verified=False,
        execution_authorized=False, target_changes_performed=False,
        artifact_bytes_verified=False, test_execution_verified=False, tests_executed=False,
        evidence_authenticity_verified=False, approval_authority_verified=False, records_changed=False,
        **pins,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="regression-comparison-replay-") as directory:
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
                [sys.executable, "-E", "-s", "-B", "regressions.py", "--input", str(fixture)],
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
