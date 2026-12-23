#!/usr/bin/env python3
"""Replay exact reports from the pinned public evidence completeness checker."""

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
    "evidence.py": (3669, "e98d33ffe6ada51646ed94826b6ecab5e2b95b827d9e034a2b7a5d4e360960fb"),
    "test_core.py": (5969, "670368c214808460d5a60b229e277be40184e41216bc89187b1e1ffa811db543"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2317, "b9f616ed9989e99e89be24787781c368c91594439000f9ac89636b31a01187c9"),
}
CASES = ("complete-mismatch-evidence", "missing-role", "stale-result-binding")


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


def row_counts(accepted):
    return dict(input_rows=accepted, accepted_records=accepted, duplicate_rows=0,
                conflict_rows=0, rejected_rows=0)


def expected_report(case, raw):
    fixture = json.loads(raw)
    complete = case == "complete-mismatch-evidence"
    missing = case == "missing-role"
    stale = case == "stale-result-binding"
    issues = []
    assessment = None
    if stale:
        issues = [dict(side="artifacts", row=2, code="RESULT_BINDING_MISMATCH")]
    else:
        if missing:
            issues = [dict(side="cases", row=1, code="EVIDENCE_ROLE_MISSING")]
        observation = dict(
            id="fictional-pressure-check", case_sha256=digest(canonical_json(fixture["cases"][0])),
            result_id="pressure-result", state="completed", output_complete=True, matched=False,
            failed_criteria=["EXPECTED_RESULT_MISMATCH"],
        )
        item = dict(id="fictional-pressure-check", missing_roles=["stdout-capture"] if missing else [],
                    incomplete_roles=[], observation=observation,
                    artifact_ids=["exit-receipt"] if missing else ["exit-receipt", "stdout-capture"],
                    ready_for_manual_evidence_review=complete)
        assessment = dict(cases=[item], all_evidence_contracts_complete=complete, test_outcomes_upgraded=False)

    pin_fields = ("cases", "expectations", "results", "run", "policy", "artifacts")
    pins = {f"{name}_sha256": None if stale else digest(canonical_json(fixture[name])) for name in pin_fields}
    report_format = "outlands-evidence-completeness-report-v1"
    scope = digest(canonical_json(dict(format=report_format, **pins))) if complete else None
    return dict(
        format=report_format, status="PASS" if complete else "REVIEW_REQUIRED",
        input_sha256=digest(raw),
        counts=dict(cases=row_counts(1), expectations=row_counts(1), results=row_counts(1),
                    artifacts=row_counts(1 if missing else 2)),
        issues=issues, assessment=assessment, qualified_scope_sha256=scope,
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
    with TemporaryDirectory(prefix="evidence-completeness-replay-") as directory:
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
                [sys.executable, "-E", "-s", "-B", "evidence.py", "--input", str(fixture)],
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
