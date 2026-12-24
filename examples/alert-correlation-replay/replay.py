#!/usr/bin/env python3
"""Replay exact reports from the pinned public Alert Correlation Planner."""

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
    "alerts.py": (2692, "f6a3d645abc79a0158dad0707531f93006310717510b179b45d96609c7117f3c"),
    "health_core.py": (2319, "61dba6ff9fd68af70e534062326c3f338cf56be309ffb4eb0e46bd60fc6cf80a"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2238, "6e9cde7d036a5549bee5d03c236b593e363d2f27d31947febcd86047c3c2fd92"),
}
CASES = ("fixed-window", "partition-isolation", "stale-component-revision")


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
    alerts = {row["id"]: row for row in fixture["alerts"]}
    valid = case != "stale-component-revision"
    report_format = "outlands-alert-correlation-report-v1"
    pins = dict.fromkeys(("components_sha256", "alerts_sha256", "policy_sha256"))
    assessment = None
    scope = None
    issues = []

    if valid:
        for side in ("components", "alerts"):
            pins[f"{side}_sha256"] = digest(canonical_json(sorted(fixture[side], key=lambda row: row["id"])))
        pins["policy_sha256"] = digest(canonical_json(fixture["policy"]))
        if case == "fixed-window":
            expected_groups = [
                (["alert-one", "alert-two"], "fictional-lantern", "latency", 0, 10, 10, "critical"),
                (["alert-three"], "fictional-lantern", "latency", 20, 30, 20, "info"),
            ]
        else:
            expected_groups = [
                (["alert-two"], "fictional-lantern", "latency", 10, 20, 10, "critical"),
                (["alert-storage"], "fictional-lantern", "storage", 10, 20, 10, "warning"),
                (["alert-beacon"], "fictional-signal-beacon", "latency", 10, 20, 10, "info"),
            ]
        groups = []
        for ids, component, key, anchor, end, last, severity in expected_groups:
            material = dict(policy_sha256=pins["policy_sha256"], alerts=[alerts[name] for name in sorted(ids)])
            groups.append(dict(
                group_sha256=digest(canonical_json(material)), alert_ids=ids, component=component,
                key=key, anchor_at=anchor, window_end=end, last_alert_at=last,
                highest_declared_severity=severity,
            ))
        assessment = dict(groups=groups, selected_alerts=3, grouped_alerts=3, suppressed_alerts=0)
        scope = digest(canonical_json(dict(format=report_format, **pins)))
    else:
        issues.append(dict(side="alerts", row=1, code="SNAPSHOT_MISMATCH"))

    return dict(
        format=report_format, status="PASS" if valid else "REVIEW_REQUIRED", input_sha256=digest(raw),
        counts=dict(components=row_counts(2 if case == "partition-isolation" else 1), alerts=row_counts(3)),
        issues=issues, assessment=assessment, qualified_scope_sha256=scope,
        declarations_independently_verified=False, content_privacy_verified=False,
        execution_authorized=False, target_changes_performed=False, observations_independently_verified=False,
        artifact_bytes_verified=False, actual_health_verified=False, notifications_sent=False,
        alerts_suppressed=False, recovery_authorized=False, recovery_performed=False,
        records_changed=False, **pins,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    reports = {}
    with TemporaryDirectory(prefix="alert-correlation-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        stage_runtime(source, runtime)
        inputs.mkdir()
        for case in CASES:
            name = f"{case}.json"
            (inputs / name).write_bytes((FIXTURES / name).read_bytes())
        scratch_before = fingerprint(scratch)

        for case in CASES:
            fixture = inputs / f"{case}.json"
            raw = fixture.read_bytes()
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "alerts.py", "--input", str(fixture)],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == scratch_before,
                    f"{case}: replay files changed.")
            exit_code = 1 if case == "stale-component-revision" else 0
            require(run.returncode == exit_code and not run.stderr, f"{case}: unexpected exit or stderr.")
            report = json.loads(run.stdout)
            require(canonical_json(report) == canonical_json(expected_report(case, raw)),
                    f"{case}: planner output differed from the seeded contract.")
            reports[case] = dict(exit_code=exit_code, report=report)

    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(result="PASS", cases=reports, fixtures_unchanged=True,
                staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-dir", type=Path, required=True,
                        help="Directory containing the pinned public planner files")
    args = parser.parse_args()
    print(json.dumps(replay(args.checker_dir), indent=2))


if __name__ == "__main__":
    main()
