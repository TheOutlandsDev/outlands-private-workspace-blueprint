#!/usr/bin/env python3
"""Replay fictional runtime observations against the pinned public classifier."""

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
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "server_runtime/__init__.py": (168, "8852b5ef0370c0c9b1b2a5f4f07c3eda8389b470ade691a0cac3b6c302c57344"),
    "server_runtime/__main__.py": (2107, "6fa45184c9fc376e2a7d7e91d2206a31cc3cfc08cb2865236b10e39e697c94ab"),
    "server_runtime/classifier.py": (6075, "96b6784e3fb184dd508836c20137b2d5311171bbb30a4e7b776dc12fd3944a59"),
}
FIXTURE_NAMES = ("outage-fallback", "scheduled-maintenance", "expected-off")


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
    for name, (size, expected_digest) in PINNED_FILES.items():
        path = source / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular public file: {name}")
        with path.open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and digest(data) == expected_digest,
                f"Pinned public classifier file did not match: {name}")
        target = runtime / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def expected_incident(source, severity, summary, runtime_status, observed_status="", expected_state="online"):
    code = "health"
    key = f"{source}|{code}|{summary}".encode("utf-8")
    return dict(
        source=source, code=code, severity=severity, summary=summary, fingerprint=digest(key),
        runtime_status=runtime_status, observed_runtime_status=observed_status, expected_state=expected_state,
    )


def verify_report(run, expected, case):
    require(run.returncode == 0 and not run.stderr, f"{case}: unexpected exit status or stderr.")
    report = json.loads(run.stdout)
    require(report.keys() == {"incidents"} and isinstance(report["incidents"], list),
            f"{case}: unexpected report shape.")
    incidents = report["incidents"]
    require(len(incidents) == len(expected), f"{case}: unexpected incident count.")
    for incident, reference in zip(incidents, expected):
        actual = {key: incident[key] for key in ("source", "code", "severity", "summary", "fingerprint")}
        for key in ("runtime_status", "observed_runtime_status", "expected_state"):
            actual[key] = incident["evidence"][key]
        require(actual == reference, f"{case}: incident details or fingerprint differed from expectations.")
    return report


def replay(source):
    fixture_entries = fingerprint(FIXTURES)
    require(fixture_entries.keys() == {"."} | {f"{case}.json" for case in FIXTURE_NAMES},
            "Expected exactly three fictional fixtures.")
    raw = {case: (FIXTURES / f"{case}.json").read_bytes() for case in FIXTURE_NAMES}
    planned = json.loads(raw["expected-off"])
    require(planned.keys() == {"stopped", "unexpectedly-online"}, "Unexpected planned-off variants.")
    inputs_by_case = {
        "outage-fallback": raw["outage-fallback"],
        "scheduled-maintenance": raw["scheduled-maintenance"],
        "stopped": json.dumps(planned["stopped"]).encode("ascii"),
        "unexpectedly-online": json.dumps(planned["unexpectedly-online"]).encode("ascii"),
    }
    expectations = {
        "outage-fallback": [expected_incident(
            "server:fictional-archive", "critical", "Archive Demo runtime is DOWN: Fictional listener check failed",
            "down",
        )],
        "scheduled-maintenance": [expected_incident(
            "server:fictional-lantern", "warning", "Lantern Demo is in SCHEDULED MAINTENANCE: Fictional restart window",
            "maintenance",
        )],
        "stopped": [],
        "unexpectedly-online": [expected_incident(
            "server:fictional-beacon", "warning", "Beacon Demo is ONLINE but configured PLANNED OFF",
            "online", observed_status="online", expected_state="planned_off",
        )],
    }

    reports = {}
    with TemporaryDirectory(prefix="server-runtime-incident-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        inputs.mkdir()
        stage_runtime(source, runtime)
        for case, data in inputs_by_case.items():
            (inputs / f"{case}.json").write_bytes(data)
        scratch_entries = fingerprint(scratch)
        for case, expected in expectations.items():
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "-m", "server_runtime",
                 "--input", str(inputs / f"{case}.json")],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixture_entries and fingerprint(scratch) == scratch_entries,
                    f"{case}: a fixture, staged input, or classifier file changed.")
            reports[case] = verify_report(run, expected, case)

    require(not scratch.exists(), "Replay scratch was not removed.")
    cases = {
        "outage-fallback": reports["outage-fallback"],
        "scheduled-maintenance": reports["scheduled-maintenance"],
        "expected-off": {"stopped": reports["stopped"], "unexpectedly-online": reports["unexpectedly-online"]},
    }
    return dict(result="PASS", cases=cases, fixtures_unchanged=True,
                staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--classifier-dir", type=Path, required=True,
                        help="Directory containing the pinned public classifier files")
    args = parser.parse_args()
    print(json.dumps(replay(args.classifier_dir), indent=2))


if __name__ == "__main__":
    main()
