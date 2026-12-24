#!/usr/bin/env python3
"""Replay exact reports from the pinned public recovery readiness planner."""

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
    "recovery.py": (4326, "9d96bbfa2c4fd08d84861637f35de493994bc14ddc5e96b9ac62b8adef34406e"),
    "health_core.py": (2319, "61dba6ff9fd68af70e534062326c3f338cf56be309ffb4eb0e46bd60fc6cf80a"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2238, "6e9cde7d036a5549bee5d03c236b593e363d2f27d31947febcd86047c3c2fd92"),
}
CASES = ("ready-for-review", "stale-health-evidence", "missing-restore-evidence")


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
    ready = case == "ready-for-review"
    stale = case == "stale-health-evidence"
    missing = case == "missing-restore-evidence"
    health_failure = ["EVIDENCE_STALE"] if stale else []
    restore_failure = ["CHECK_EVIDENCE_MISSING"] if missing else []
    issues = [dict(side="incidents", row=1, code=code) for code in health_failure + restore_failure]
    details = [
        dict(role="component-health", check_id="check-component-health", evidence_id="evidence-component-health",
             declared_outcome="pass", age=61 if stale else 60, future=False, fresh=not stale,
             failed_criteria=health_failure),
        dict(role="incident-resolution", check_id="check-incident-resolution", evidence_id="evidence-incident-resolution",
             declared_outcome="pass", age=12, future=False, fresh=True, failed_criteria=[]),
        dict(role="restore-drill", check_id="check-restore-drill", evidence_id=None if missing else "evidence-restore-drill",
             declared_outcome=None if missing else "pass", age=None if missing else 5, future=False, fresh=not missing,
             failed_criteria=restore_failure),
    ]
    assessment = dict(
        incidents=[dict(id="fictional-restart-incident", missing_roles=[], checks=details,
                        ready_for_manual_recovery_review=ready)],
        all_required_check_declarations_ready=ready,
    )
    pins = {
        f"{name}_sha256": digest(canonical_json(sorted(fixture[name], key=lambda row: row["id"])))
        for name in ("components", "incidents", "checks", "evidence")
    }
    pins["policy_sha256"] = digest(canonical_json(fixture["policy"]))
    report_format = "outlands-recovery-readiness-report-v1"
    scope = digest(canonical_json(dict(format=report_format, as_of=100, **pins))) if ready else None
    return dict(
        format=report_format, status="PASS" if ready else "REVIEW_REQUIRED", input_sha256=digest(raw),
        counts=dict(components=row_counts(1), incidents=row_counts(1), checks=row_counts(3),
                    evidence=row_counts(2 if missing else 3)),
        issues=issues, as_of=100, assessment=assessment, qualified_scope_sha256=scope,
        declarations_independently_verified=False, content_privacy_verified=False,
        execution_authorized=False, target_changes_performed=False, observations_independently_verified=False,
        artifact_bytes_verified=False, actual_health_verified=False, notifications_sent=False,
        alerts_suppressed=False, recovery_authorized=False, recovery_performed=False, records_changed=False, **pins,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    ready, stale, missing = (json.loads((FIXTURES / f"{case}.json").read_bytes()) for case in CASES)
    health, resolution, restore = ready["evidence"]
    require(ready["as_of"] == 100 and ready["policy"]["maximum_evidence_age"] == 60
            and health["observed_at"] == 40, "Unexpected observation age boundary.")
    require(stale == dict(ready, evidence=[dict(health, observed_at=39), resolution, restore]),
            "The stale fixture must change just the health observation time.")
    require(missing == dict(ready, evidence=[health, resolution]),
            "The missing fixture must remove just the restore evidence.")
    results = {}
    with TemporaryDirectory(prefix="recovery-readiness-replay-") as directory:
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
                [sys.executable, "-E", "-s", "-B", "recovery.py", "--input", str(fixture)],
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
