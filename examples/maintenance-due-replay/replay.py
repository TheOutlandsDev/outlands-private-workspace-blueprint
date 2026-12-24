#!/usr/bin/env python3
"""Replay exact reports from the pinned public Maintenance Due Planner."""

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
    "due.py": (4369, "06d970493b9c37e8f3a09c6e7ef395f539fd85b3dec849a9ae6faed8d36db98b"),
    "service_core.py": (2821, "cf2285d86b2370fe3636a1adc6aa63839de5242eb78d701bd110571610180a80"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2198, "1332166bb99250b162c6b4d9af3a9c0b3d348a6e860c09956abe523d962dd7c6"),
}
CASE_NAMES = ("usage-threshold", "stale-usage", "time-threshold")


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(data):
    return sha256(data).hexdigest()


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
                f"Pinned public planner file did not match: {name}")
        (runtime / name).write_bytes(data)


def row_counts(accepted):
    return dict(input_rows=accepted, accepted_records=accepted, duplicate_rows=0,
                conflict_rows=0, rejected_rows=0)


def expected_report(case, raw):
    cutoff, meter_age, due_state, time_due, usage_due, codes = {
        "usage-threshold": (100, 10, "due", False, True, ["MAINTENANCE_DUE"]),
        "stale-usage": (100, 11, "unknown", False, None, ["METER_STALE"]),
        "time-threshold": (120, 31, "due", True, None, ["MAINTENANCE_DUE", "METER_STALE"]),
    }[case]
    assessment = dict(
        id="fictional-blower-service", asset_id="fictional-blower", due_state=due_state,
        due_by_time=time_due, due_by_usage=usage_due, next_due_at=120, due_usage=150,
        meter_fresh=usage_due is not None, meter_age=meter_age, remaining_usage=0,
        remaining_time=0 if time_due else 20,
    )
    return dict(
        format="outlands-maintenance-due-review-v1", status="REVIEW_REQUIRED",
        input_sha256=digest(raw), counts=dict(meters=row_counts(1), plans=row_counts(1)),
        issues=[dict(side="plans", row=1, code=code) for code in codes],
        as_of=cutoff, assessments=[assessment],
        declarations_independently_verified=False, content_privacy_verified=False,
        execution_authorized=False, target_changes_performed=False,
        meter_sources_verified=False, interval_suitability_verified=False,
        schedule_created=False, service_performed=False, live_clock_used=False,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASE_NAMES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    raws = {case: (FIXTURES / f"{case}.json").read_bytes() for case in CASE_NAMES}
    usage, stale, time = (json.loads(raws[case]) for case in CASE_NAMES)
    meter, = usage["meters"]
    plan, = usage["plans"]
    require(usage["as_of"] == 100 and usage["maximum_meter_age"] == 10
            and meter["observed_at"] == 90 and meter["total_usage"] == 150
            and plan["last_service_at"] == 20 and plan["time_interval"] == 100
            and plan["last_service_usage"] == 100 and plan["usage_interval"] == 50,
            "Unexpected baseline thresholds.")
    require(stale == dict(usage, meters=[dict(meter, observed_at=89)]),
            "The stale fixture must change only the meter observation tick.")
    require(time == dict(stale, as_of=120), "The time fixture must change only the cutoff.")

    reports = {}
    with TemporaryDirectory(prefix="maintenance-due-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        stage_runtime(source, runtime)
        inputs.mkdir()
        for case, raw in raws.items():
            (inputs / f"{case}.json").write_bytes(raw)
        scratch_before = fingerprint(scratch)

        for case in CASE_NAMES:
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "due.py", "--input", str(inputs / f"{case}.json")],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == scratch_before,
                    f"{case}: a fixture, staged input, or planner file changed.")
            require(run.returncode == 1 and not run.stderr, f"{case}: unexpected exit status or stderr.")
            report = json.loads(run.stdout)
            expected = expected_report(case, raws[case])
            require(json.dumps(report, sort_keys=True) == json.dumps(expected, sort_keys=True),
                    f"{case}: report differed from the seeded contract.")
            reports[case] = dict(exit_code=run.returncode, report=report)

    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(result="PASS", cases=reports, fixtures_unchanged=True,
                staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--planner-dir", type=Path, required=True,
                        help="Directory containing the pinned public planner files")
    args = parser.parse_args()
    print(json.dumps(replay(args.planner_dir), indent=2))


if __name__ == "__main__":
    main()
