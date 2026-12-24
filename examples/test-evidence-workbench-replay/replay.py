#!/usr/bin/env python3
"""Run the pinned fictional arithmetic checks and verify their saved evidence."""

import argparse
import base64
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "evidence/__init__.py": (88, "5f5de8502453680b0ee61660a29982d2c8445624923f44bc7f847ae7bd0cd271"),
    "evidence/application.py": (16963, "bd53212f98bac19aa0a223ee880769b336b745c94a6f3fd9f1141205a858ca39"),
    "evidence/contracts.py": (3572, "d0b23e8d5c5e029a0254de76a231b52fadd13351047461584c22549f5c875ee2"),
    "evidence/jobs.py": (2186, "f6013597f456769e9f34b5d3bdbaacfe66f01526bc0c51cf8a742300a7d32aac"),
    "evidence/runner.py": (6416, "96fec2969a11ee6f3f014948b8961588204cafec92b50f275fe1ef57ccd683d7"),
    "evidence/runtime.py": (6728, "61339bc2d2777761c92065f740fa9b7c3c044c9e6c7a42a7014280520cf41f25"),
    "evidence/schema.sql": (1537, "0fc838f02d08c1e94f89dea866bfaf438de81b0cbe122984a9206649d531081d"),
    "evidence/vendor/__init__.py": (52, "eb915053ace1e183fa0d7d12bdadb8dc403c8abb4b10f93fb4a003112de19c2c"),
    "evidence/vendor/store_io.py": (7899, "0fcb16eecf1abed7d83ec9cf603a7b25cf4bea5e15be301d1ff2e76a67ab81e0"),
    "examples/sample-cases.json": (1971, "73eea596f10fdb53f269fc6be0a3387da2056f8de61a7c798acc1aa540efcf74"),
    "workbench.py": (3218, "7fc2aea3a812e4d5fb0c4f8c35cba9a6a14543a8c76c9c6e30ec2a7b9dd460de"),
}
FIXTURE = "examples/sample-cases.json"
TOTAL = "sample-total"
MISMATCH = "sample-mismatch"
CHECKS = dict(code_reviewed=True, authority=True, input_reviewed=True, effects_reviewed=True)
EXPECTED_STDOUT = b'{"total": 8}\n'


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def regular_bytes(path):
    require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular file: {path.name}")
    return path.read_bytes()


def verify_pins(source, stage=None):
    for name, (size, digest) in PINNED_FILES.items():
        path = source / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular Workbench file: {name}")
        with path.open("rb") as reader:
            data = reader.read(size + 1)
        require(len(data) == size and sha256(data).hexdigest() == digest,
                f"Public Workbench file differs from its pin: {name}")
        if stage is not None:
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


def cli(runtime, workspace, command, *args, exit_code=0):
    run = subprocess.run(
        [sys.executable, "-E", "-s", "-B", "workbench.py", "--workspace", str(workspace), command, *args],
        cwd=runtime, env={"LC_ALL": "C.UTF-8", "PATH": str(runtime)},
        stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
    )
    require(run.returncode == exit_code and run.stderr == b"", f"Unexpected status from {command}.")
    lock = workspace / ".session-lock"
    require(not lock.exists() and not lock.is_symlink(), "CLI left a session lock.")
    return json.loads(run.stdout)


def request(runtime, workspace, command, name, value, exit_code=0):
    relative = f"inbox/{name}.json"
    with (workspace / relative).open("xb") as output:
        output.write(canonical(value))
    return cli(runtime, workspace, command, "--file", relative, exit_code=exit_code)


def approve_case(runtime, workspace, identifier, seed):
    revision = cli(runtime, workspace, "show", "--case", identifier)
    expected = 8 if identifier == TOTAL else 9
    require(revision["definition"] == seed and revision["version"] == 1 and revision["parent_sha256"] is None
            and revision["trust"] == {"status": "pending", "row_version": 0}
            and seed["input"] == {"values": [3, 5]}
            and seed["expected"] == dict(exit_code=0, stdout={"total": expected}, stderr=""),
            f"Unexpected initial {identifier} revision.")
    fields = {key: revision[key] for key in ("version", "parent_sha256", "definition")}
    pin = sha256(canonical(fields)).hexdigest()
    require(revision["sha256"] == pin, "Case revision hash differed.")
    approval = request(runtime, workspace, "trust", f"trust-{identifier}", dict(
        case_id=identifier, case_sha256=pin, expected_version=0, status="approved",
        actor="fictional_operator", note="Reviewed the pinned fictional sum and its local inputs.", checks=CHECKS,
    ))
    trust = approval["trust"]
    require(approval["executed"] is False and trust["case_sha256"] == pin and trust["case_id"] == identifier
            and trust["status"] == "approved" and trust["row_version"] == 1 and trust["checks"] == CHECKS,
            "Trust record was not bound to the exact seeded case.")
    return dict(case_id=identifier, version=1, case_sha256=pin, definition=seed, trust_at_start=trust)


def assert_run(runtime, workspace, suite, plan):
    receipt = request(runtime, workspace, "run", "run-reviewed", plan)
    identifier = receipt["artifact_id"]
    require(receipt["saved"] is True and receipt["status"] == "completed"
            and re.fullmatch(r"[0-9a-f]{32}", identifier), "Expected a completed, persisted artifact.")
    artifact = cli(runtime, workspace, "artifact", "--id", identifier)
    payload = artifact["payload"]
    require(artifact["artifact_id"] == payload["artifact_id"] == identifier
            and artifact["artifact_sha256"] == receipt["artifact_sha256"] == sha256(canonical(payload)).hexdigest()
            and artifact["review"] == {"status": "pending", "row_version": 0}
            and payload["format"] == "outlands-test-evidence-v1" and payload["suite"] == suite,
            "Saved evidence hash, review status, or case and trust pins differed.")
    result = payload["result"]
    counts = dict(planned=2, attempted=2, matched=1, unmatched=1, not_started=0)
    require(result["status"] == "completed" and result["complete"] is True
            and {key: result[key] for key in counts} == counts and len(result["cases"]) == 2,
            "Suite evidence counts differed.")
    for case, snapshot, passed in zip(result["cases"], suite, (True, False)):
        observed = case["observed"]
        definition = snapshot["definition"]
        require(case["case_id"] == snapshot["case_id"] and case["case_sha256"] == snapshot["case_sha256"]
                and observed["status"] == "completed" and observed["owned_child_started"] is True
                and observed["passed"] is passed and observed["exit_code"] == 0
                and observed["stdout_json_valid"] is True and observed["stdout_json"] == {"total": 8}
                and observed["expected"] == definition["expected"]
                and observed["matches"] == dict(exit_code=True, stdout=passed, stderr=True)
                and observed["script_sha256"] == sha256(definition["script"].encode()).hexdigest()
                and observed["input_sha256"] == sha256(canonical(definition["input"])).hexdigest(),
                f"Expected or observed result differed for {case['case_id']}.")
        require(set(observed["streams"]) == {"stdout", "stderr"}, "Unexpected capture stream.")
        for stream, raw in (("stdout", EXPECTED_STDOUT), ("stderr", b"")):
            capture = observed["streams"][stream]
            require(base64.b64decode(capture["base64"], validate=True) == raw and capture["text"] == raw.decode()
                    and capture["bytes"] == len(raw) and capture["sha256"] == sha256(raw).hexdigest()
                    and capture["utf8_valid"] is True and capture["truncated"] is False
                    and capture["hash_scope"] == "captured_bytes", f"Exact {stream} bytes or capture hash differed.")

    database = workspace / "database/workbench.sqlite3"
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        connection.execute("PRAGMA trusted_schema=OFF")
        rows = connection.execute("SELECT artifact_id,artifact_sha256,payload_json FROM artifacts").fetchall()
        require(rows == [(identifier, artifact["artifact_sha256"], canonical(payload).decode())],
                "SQLite artifact differs from the CLI receipt.")
    return artifact


def run_files(workspace, definition):
    root = workspace / "runs"
    entries = {}
    script = definition["script"].encode()
    inputs = canonical(definition["input"])
    for path in sorted(root.iterdir()):
        require(stat.S_ISDIR(path.lstat().st_mode) and re.fullmatch(r"[0-9a-f]{32}", path.name)
                and {file.name for file in path.iterdir()} == {"check.py", "input.json"},
                "Unexpected run directory layout.")
        staged = regular_bytes(path / "check.py"), regular_bytes(path / "input.json")
        require(staged == (script, inputs), "The staged script or input bytes differed.")
        entries[path.name] = tuple(sha256(raw).hexdigest() for raw in staged)
    return entries


def refuse_stale_plan(runtime, workspace, suite, plan, artifact):
    changed = suite[1]
    original = changed["definition"]
    new_definition = dict(original, title="Fictional mismatch revision two")
    saved = request(runtime, workspace, "save-case", "revise-mismatch", dict(
        definition=new_definition, expected_sha256=changed["case_sha256"],
    ))
    latest = cli(runtime, workspace, "show", "--case", MISMATCH)
    require(saved["created"] is True and saved["version"] == latest["version"] == 2
            and saved["case_sha256"] == latest["sha256"] != changed["case_sha256"]
            and latest["parent_sha256"] == changed["case_sha256"] and latest["definition"] == new_definition
            and latest["trust"] == {"status": "pending", "row_version": 0},
            "Expected a new revision without inherited trust.")
    database = workspace / "database/workbench.sqlite3"
    before = regular_bytes(database)
    runs_before = run_files(workspace, original)
    require(len(runs_before) == 2, "Expected exactly two staged arithmetic runs.")
    refused = request(runtime, workspace, "run", "run-stale", plan, exit_code=2)
    persisted = cli(runtime, workspace, "artifacts")
    require(refused == {"error": "CASE_REVISION_CONFLICT"} and run_files(workspace, original) == runs_before
            and len(persisted["artifacts"]) == 1 and regular_bytes(database) == before
            and cli(runtime, workspace, "artifact", "--id", artifact["artifact_id"]) == artifact,
            "Stale plan changed staged runs, SQLite, or the original evidence.")


def replay(runtime, workspace):
    initial = cli(runtime, workspace, "init")
    database = workspace / "database/workbench.sqlite3"
    require(initial == {"status": "INITIALIZED", "cases": []} and stat.S_ISREG(database.lstat().st_mode),
            "Expected a fresh disposable SQLite store.")
    fixture = regular_bytes(runtime / FIXTURE)
    copied = workspace / "inbox/sample-cases.json"
    require(regular_bytes(copied) == fixture, "Initialized sample fixture bytes differed.")
    imported = cli(runtime, workspace, "import", "--file", "inbox/sample-cases.json")
    seed = {case["case_id"]: case for case in json.loads(fixture)["cases"]}
    require(imported["executed"] is False and {row["case_id"] for row in imported["cases"]} == seed.keys(),
            "Fixture import did not save the expected cases without execution.")
    suite = [approve_case(runtime, workspace, key, seed[key]) for key in (TOTAL, MISMATCH)]
    require(not any((workspace / "runs").iterdir()) and cli(runtime, workspace, "artifacts") == {"artifacts": []},
            "Execution occurred before explicit run.")
    plan = dict(cases=[dict(case_id=row["case_id"], expected_sha256=row["case_sha256"], trust_version=1)
                       for row in suite])
    artifact = assert_run(runtime, workspace, suite, plan)
    refuse_stale_plan(runtime, workspace, suite, plan, artifact)
    require(regular_bytes(copied) == fixture, "Copied fixture hash changed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbench-dir", type=Path, required=True, help="Prepared public CLI and fictional fixture")
    args = parser.parse_args()
    source = args.workbench_dir.resolve(strict=True)
    with TemporaryDirectory(prefix="test-evidence-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        verify_pins(source, stage=runtime)
        replay(runtime, scratch / "evidence")
        verify_pins(runtime)
        verify_pins(source)
    require(not scratch.exists(), "Disposable SQLite workspace or runtime was left behind.")
    print(json.dumps({
        "result": "PASS",
        "matching_check": dict(expected=8, observed=8, matched=True),
        "mismatched_check": dict(expected=9, observed=8, matched=False),
        "stdout_sha256": sha256(EXPECTED_STDOUT).hexdigest(),
        "stale_plan": dict(error="CASE_REVISION_CONFLICT", new_runs=0, new_artifacts=0,
                           prior_evidence_and_sqlite_unchanged=True),
        "fixture_hash_unchanged": True,
        "disposable_workspace_cleaned": True,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
