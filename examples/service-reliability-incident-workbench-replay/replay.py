#!/usr/bin/env python3
"""Replay three fictional service reliability workflows with the pinned CLI."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parent / "fixtures"
FIXTURE_NAMES = {"availability.json", "recovery.json", "fresh-observation.json"}
PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "examples/sample-recording.json": (4286, "588aca28b6a8db328c551fd58ed465b044b1715dae3b7a9ccfa0330ea144f35e"),
    "reliability/__init__.py": (81, "4703432caa9b2379b262e150acb3a7b19d17a30de6cc23cce1b6129894ed0618"),
    "reliability/application.py": (11824, "ac99d8b3d856df8366952fe680980aec4d0d3acd7d64b13a18b3e5b73449b4f1"),
    "reliability/contracts.py": (6355, "4712a80b51e577a96fb952b3f7cf4a583124881c3d46c8e7bc9dcd058efc0e84"),
    "reliability/engine.py": (8875, "a5ff534d0ab713fecc3ffca0d7a3e5222e50d5427d68a1c42174d61380ebd9ac"),
    "reliability/runtime.py": (6742, "1ba7223961a45211bb3d14a96b5f89475cd7dcfa8926c3770855cd835c3b9b6e"),
    "reliability/schema.sql": (451, "3b47e4a6febe0a374356aae70b66ee126d8163873dc9b25ed3f856d6a6c33084"),
    "reliability/vendor/__init__.py": (52, "eb915053ace1e183fa0d7d12bdadb8dc403c8abb4b10f93fb4a003112de19c2c"),
    "reliability/vendor/store_io.py": (7899, "0fcb16eecf1abed7d83ec9cf603a7b25cf4bea5e15be301d1ff2e76a67ab81e0"),
    "workbench.py": (2713, "c8c2aa3e2a5ad43d8e3452a64f84e6a66345134afbf5be71bfca6eb9ae149a2a"),
}
EXPORT_FILES = {
    "availability.csv", "case.json", "history.json", "incidents.csv",
    "recording.json", "report.json", "review.json", "timeline.csv",
}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def regular_bytes(path):
    require(stat.S_ISREG(path.lstat().st_mode), "Expected a regular replay file.")
    return path.read_bytes()


def fingerprint(root):
    records = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        regular = stat.S_ISREG(info.st_mode)
        require(regular or stat.S_ISDIR(info.st_mode), "Unexpected entry in replay directory.")
        digest = sha256(path.read_bytes()).hexdigest() if regular else None
        records[path.relative_to(root).as_posix()] = (info.st_mode, info.st_mtime_ns, digest)
    return records


def stage_runtime(source, runtime):
    for name, (size, digest) in PINNED_FILES.items():
        original = source / name
        require(stat.S_ISREG(original.lstat().st_mode), f"Expected a regular Workbench file: {name}")
        with original.open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and sha256(data).hexdigest() == digest,
                f"Public Workbench file differs from its pin: {name}")
        staged = runtime / name
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes(data)


def cli(runtime, workspace, command, *args, exit_code=0):
    run = subprocess.run(
        [sys.executable, "-E", "-s", "-B", "workbench.py", "--workspace", str(workspace), command, *args],
        cwd=runtime, env={"LC_ALL": "C.UTF-8", "PATH": str(runtime)},
        stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
    )
    require(run.returncode == exit_code and run.stderr == b"",
            f"{workspace.name}: unexpected exit or error output from {command}.")
    require(not (workspace / ".session-lock").exists(), f"{workspace.name}: CLI left a session lock.")
    return json.loads(run.stdout)


def import_recording(runtime, workspace, fixture):
    require(cli(runtime, workspace, "init") == {"status": "INITIALIZED", "cases": []},
            f"{workspace.name}: expected an empty workspace.")
    name = fixture.name
    (workspace / "inbox" / name).write_bytes(regular_bytes(fixture))
    created = cli(runtime, workspace, "import", "--file", f"inbox/{name}")
    require(created["version"] == 1, f"{workspace.name}: expected the first saved revision.")
    return cli(runtime, workspace, "show", "--case", created["case_id"])


def availability_case(runtime, workspace):
    selected = import_recording(runtime, workspace, FIXTURES / "availability.json")
    availability = selected["report"]["availability"]
    expected = {
        "start": "2042-07-01T12:00:00Z", "end": "2042-07-01T12:01:40Z", "tail_extrapolated": False,
        "services": [{
            "service_id": "cedar",
            "seconds": dict(healthy=30, degraded=0, down=25, unknown=25, maintenance=20, planned_off=0),
            "total_seconds": 100, "eligible_seconds": 80, "known_seconds": 55,
            "healthy_fraction_of_known_seconds": 30 / 55, "observation_coverage_fraction": 55 / 80,
        }],
    }
    require(availability == expected, "Availability buckets, window, or denominators differed.")
    return availability


def write_command(workspace, name, value):
    path = workspace / "inbox" / name
    with path.open("x", encoding="utf-8") as output:
        json.dump(value, output, allow_nan=False)
    return f"inbox/{name}"


def append_fresh(runtime, workspace, before):
    fresh = json.loads(regular_bytes(FIXTURES / "fresh-observation.json"))
    command = dict(
        case_id=before["case_id"], expected_sha256=before["sha256"],
        command=dict(operation="ingest", actor="fictional_operator", reason="Fictional distinct reading",
                     data=dict(snapshots=[fresh])),
    )
    added = cli(runtime, workspace, "act", "--file", write_command(workspace, "append.json", command))
    current = cli(runtime, workspace, "show", "--case", before["case_id"])
    require(added["version"] == current["version"] == 2 and added["sha256"] == current["sha256"]
            and current["parent_sha256"] == before["sha256"] and current["sha256"] != before["sha256"],
            f"{workspace.name}: second revision or its parent did not match.")
    return current


def recovery_case(runtime, workspace):
    before = import_recording(runtime, workspace, FIXTURES / "recovery.json")
    current = append_fresh(runtime, workspace, before)
    old_incidents, new_incidents = before["report"]["incidents"], current["report"]["incidents"]
    require(len(old_incidents) == len(new_incidents) == 1, "Expected one health incident throughout recovery.")
    old, new = old_incidents[0], new_incidents[0]
    require(old["incident_id"] == new["incident_id"] and old["kind"] == new["kind"] == "health",
            "Recovery changed the incident identity.")
    keys = ("state", "clean_count", "resolved_at")
    cached, distinct = ({key: row[key] for key in keys} for row in (old, new))
    require(cached == dict(state="monitoring", clean_count=1, resolved_at=None)
            and distinct == dict(state="resolved", clean_count=2, resolved_at="2042-07-01T12:00:03Z"),
            "Cached and distinct observations did not produce the expected recovery states.")
    return dict(after_cached=cached, after_distinct=distinct)


def verify_export(workspace, exported, selected, review):
    directory = exported["directory"]
    require(re.fullmatch(r"reports/[0-9a-f]{32}", directory) is not None, "Unexpected export path.")
    root = workspace / directory
    require(fingerprint(workspace / "reports").keys() == {".", root.name}
            | {f"{root.name}/{name}" for name in EXPORT_FILES | {"manifest.json"}},
            "Export directory differs from the expected file set.")
    payloads = {name: regular_bytes(root / name) for name in sorted(EXPORT_FILES)}
    manifest = json.loads(regular_bytes(root / "manifest.json"))
    expected = dict(
        format="outlands-private-reliability-export-v1", case_id=selected["case_id"],
        case_sha256=selected["sha256"], version=2, public_release_authorized=False,
        observations_independently_verified=False, execution_performed=False,
        files={name: dict(bytes=len(data), sha256=sha256(data).hexdigest()) for name, data in payloads.items()},
    )
    require(manifest == expected == exported["manifest"], "Export manifest hashes, lengths, or revision differed.")
    require(json.loads(payloads["case.json"]) == selected and json.loads(payloads["review.json"]) == review
            and json.loads(payloads["report.json"]) == selected["report"],
            "Export payloads did not describe the reviewed case.")
    return manifest


def export_case(runtime, workspace):
    before = import_recording(runtime, workspace, FIXTURES / "recovery.json")
    current = append_fresh(runtime, workspace, before)
    review = dict(case_id=current["case_id"], expected_sha256=before["sha256"], actor="fictional_reviewer",
                  reason="Fictional reviewed handoff", checks=dict(quality=True, privacy=True, rights=True, context=True))
    database = workspace / "database"
    before_export = fingerprint(database)
    refusal = cli(runtime, workspace, "export", "--file", write_command(workspace, "old-review.json", review),
                  exit_code=2)
    require(refusal == {"error": "CASE_REVISION_CONFLICT"} and not any((workspace / "reports").iterdir())
            and fingerprint(database) == before_export,
            "Stale review did not leave the report directory and database unchanged.")
    review["expected_sha256"] = current["sha256"]
    exported = cli(runtime, workspace, "export", "--file", write_command(workspace, "current-review.json", review))
    manifest = verify_export(workspace, exported, current, review)
    require(fingerprint(database) == before_export, "Reviewed export changed the database.")
    return dict(stale_review_exit_code=2, stale_review_error=refusal["error"],
                database_unchanged=True, manifest=manifest)


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    require(fixtures_before.keys() == {".", *FIXTURE_NAMES}, "Expected exactly three fictional fixtures.")
    with TemporaryDirectory(prefix="service-reliability-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        stage_runtime(source, runtime)
        runtime_before = fingerprint(runtime)
        cases = dict(availability=availability_case(runtime, scratch / "availability"),
                     recovery=recovery_case(runtime, scratch / "recovery"),
                     export=export_case(runtime, scratch / "export"))
        require(fingerprint(FIXTURES) == fixtures_before and fingerprint(runtime) == runtime_before,
                "A fixture or staged Workbench file changed.")
        for name, fixture in (("availability", "availability.json"), ("recovery", "recovery.json"),
                              ("export", "recovery.json")):
            require(regular_bytes(scratch / name / "inbox" / fixture) == regular_bytes(FIXTURES / fixture),
                    f"{name}: the staged recording changed.")
    require(not scratch.exists(), "Temporary workspaces or reports were not removed.")
    return dict(result="PASS", cases=cases, export_manifests_verified=1, fixtures_unchanged=True,
                staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbench-dir", type=Path, required=True, help="Directory of pinned public CLI files")
    args = parser.parse_args()
    print(json.dumps(replay(args.workbench_dir), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
