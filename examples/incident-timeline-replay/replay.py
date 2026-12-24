#!/usr/bin/env python3
"""Replay exact reports from the pinned public Incident Timeline Checker."""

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
    "incidents.py": (3405, "37173ac22d5eec328f0b87a805c7291b301640b6211190c7aa9c27451e9b7ffd"),
    "health_core.py": (2319, "61dba6ff9fd68af70e534062326c3f338cf56be309ffb4eb0e46bd60fc6cf80a"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2238, "6e9cde7d036a5549bee5d03c236b593e363d2f27d31947febcd86047c3c2fd92"),
}
CASES = ("resolved", "reopen-at-cutoff", "invalid-transition")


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


def expected_report(raw, state, effective_ids, future_ids):
    fixture = json.loads(raw)
    valid = state is not None
    report_format = "outlands-incident-timeline-report-v1"
    as_of = fixture["as_of"]
    sides = ("components", "incidents", "events")
    pins = {
        f"{side}_sha256": digest(canonical_json(sorted(fixture[side], key=lambda row: row["id"])))
        if valid else None
        for side in sides
    }
    assessment = None
    scope = None
    issues = []
    if valid:
        history = dict(
            id="fictional-lantern-incident", state_as_of=state, resolved_as_of=state == "resolved",
            effective_event_ids=effective_ids, future_event_ids=future_ids,
        )
        assessment = dict(incidents=[history], all_selected_histories_present_and_effective=True)
        scope = digest(canonical_json(dict(format=report_format, as_of=as_of, **pins)))
    else:
        issues.append(dict(side="events", row=3, code="TRANSITION_INVALID"))
    return dict(
        format=report_format, status="PASS" if valid else "REVIEW_REQUIRED", input_sha256=digest(raw),
        counts={side: row_counts(len(fixture[side])) for side in sides}, issues=issues, as_of=as_of,
        assessment=assessment, qualified_scope_sha256=scope, declarations_independently_verified=False,
        content_privacy_verified=False, execution_authorized=False, target_changes_performed=False,
        observations_independently_verified=False, artifact_bytes_verified=False, actual_health_verified=False,
        notifications_sent=False, alerts_suppressed=False, recovery_authorized=False, recovery_performed=False,
        records_changed=False, **pins,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    raws = {case: (FIXTURES / f"{case}.json").read_bytes() for case in CASES}
    resolved, reopen, invalid = (json.loads(raws[case]) for case in CASES)
    events = resolved["events"]
    require(
        resolved["as_of"] == 25
        and [(event["id"], event["ordinal"], event["at"], event["action"]) for event in events]
        == [("event-1", 1, 10, "open"), ("event-2", 2, 15, "acknowledge"), ("event-3", 3, 20, "resolve")],
        "Unexpected resolved timeline.",
    )
    reopening = dict(events[-1], id="event-4", ordinal=4, at=40, action="reopen")
    require(reopen == dict(resolved, events=[*events, reopening], as_of=40),
            "The cutoff case must add only the scheduled reopen and advance the cutoff.")
    require(invalid == dict(resolved, events=[*events[:2], dict(events[2], action="reopen")]),
            "The invalid case must change only the final action.")
    raws["before-reopen"] = canonical_json(dict(reopen, as_of=39))
    effective = ["event-1", "event-2", "event-3"]
    expectations = {
        "resolved": ("resolved", effective, []),
        "before-reopen": ("resolved", effective, ["event-4"]),
        "reopen-at-cutoff": ("open", [*effective, "event-4"], []),
        "invalid-transition": (None, [], []),
    }
    reports = {}
    with TemporaryDirectory(prefix="incident-timeline-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        stage_runtime(source, runtime)
        inputs.mkdir()
        for name, raw in raws.items():
            (inputs / f"{name}.json").write_bytes(raw)
        scratch_before = fingerprint(scratch)

        for name, (state, effective_ids, future_ids) in expectations.items():
            fixture = inputs / f"{name}.json"
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "incidents.py", "--input", str(fixture)],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == scratch_before,
                    f"{name}: replay files changed.")
            exit_code = 1 if state is None else 0
            require(run.returncode == exit_code and not run.stderr, f"{name}: unexpected exit or stderr.")
            report = json.loads(run.stdout)
            expected = expected_report(raws[name], state, effective_ids, future_ids)
            require(canonical_json(report) == canonical_json(expected),
                    f"{name}: checker output differed from the seeded contract.")
            reports[name] = dict(exit_code=exit_code, report=report)

    require(not scratch.exists(), "Replay scratch was not removed.")
    cases = {
        "resolved": reports["resolved"],
        "reopen-at-cutoff": dict(before=reports["before-reopen"], at=reports["reopen-at-cutoff"]),
        "invalid-transition": reports["invalid-transition"],
    }
    return dict(result="PASS", cases=cases, fixtures_unchanged=True, staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-dir", type=Path, required=True,
                        help="Directory containing the pinned public checker files")
    args = parser.parse_args()
    print(json.dumps(replay(args.checker_dir), indent=2))


if __name__ == "__main__":
    main()
