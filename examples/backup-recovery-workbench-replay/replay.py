#!/usr/bin/env python3
"""Exercise the pinned public backup and recovery CLI with disposable state."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


FIXTURE = Path(__file__).resolve().parent / "fixtures/source-tree.json"
PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "examples/sample-tree.json": (1085, "f134a8df9a005cbc8974c265366ba4d8189ec9461b622393b6f7c9a08f1623cb"),
    "recovery/__init__.py": (74, "4240c1eb229d1eae787a4eef30a6d8892a6469ccc1c998ea1862041e078de2a3"),
    "recovery/application.py": (10543, "b6437e6ccb273b328d95324022e14475f7752f187017453966635a9c2f077f4c"),
    "recovery/contracts.py": (3161, "120d1b05d073014891fb755094e56659e102e6abfba3921bc4170cfd40d56c0f"),
    "recovery/filesystem.py": (10597, "8bc1d26d003cc23388d98a2ddc75cb9c0bb000ffc2f484c6333ae9b39674d58a"),
    "recovery/journal.py": (5739, "047059e2b44fcc2b83de7a8ba71dd347a6dc0a1225530a9805b40e4171219889"),
    "recovery/runtime.py": (6730, "b04dd82eb58339919ca2304d6dd2d5f47341a244fe71c82783d4c6977e92da4c"),
    "recovery/schema.sql": (398, "3f9cc678c8ff5abd2c99f74f44263b318dc16e7690eb0fd5745df4b80ed2044f"),
    "recovery/vendor/__init__.py": (52, "eb915053ace1e183fa0d7d12bdadb8dc403c8abb4b10f93fb4a003112de19c2c"),
    "recovery/vendor/store_io.py": (7899, "0fcb16eecf1abed7d83ec9cf603a7b25cf4bea5e15be301d1ff2e76a67ab81e0"),
    "workbench.py": (2660, "4038fcb015cce572db117d7231869cfec0fe58a42a1e82f069b8882fd78e0d22"),
}
DIRECTORIES = ["data", "empty-dir", "notes"]
FILES = ("data/cedar.csv", "empty.txt", "notes/restore.txt")
MISMATCH = "SNAPSHOT_MANIFEST_HASH_MISMATCH"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def regular_bytes(path):
    require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular file: {path.name}")
    return path.read_bytes()


def file_record(data):
    return dict(bytes=len(data), sha256=sha256(data).hexdigest())


def fingerprint(root):
    entries = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        regular = stat.S_ISREG(info.st_mode)
        require(regular or stat.S_ISDIR(info.st_mode), "Unexpected entry in replay tree.")
        digest = file_record(path.read_bytes()) if regular else None
        entries[path.relative_to(root).as_posix()] = (info.st_mode, info.st_mtime_ns, digest)
    return entries


def stage_runtime(source, runtime):
    for name, (size, digest) in PINNED_FILES.items():
        path = source / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular Workbench file: {name}")
        with path.open("rb") as reader:
            data = reader.read(size + 1)
        require(len(data) == size and sha256(data).hexdigest() == digest,
                f"Public Workbench file differs from its pin: {name}")
        target = runtime / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def cli(runtime, workspace, command, *args, exit_code=0):
    run = subprocess.run(
        [sys.executable, "-E", "-s", "-B", "workbench.py", "--workspace", str(workspace), command, *args],
        cwd=runtime, env={"LC_ALL": "C.UTF-8", "PATH": str(runtime)},
        stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
    )
    require(run.returncode == exit_code and run.stderr == b"",
            f"{workspace.name}: unexpected status from {command}.")
    lock = workspace / ".session-lock"
    require(not lock.exists() and not lock.is_symlink(), f"{workspace.name}: CLI left a session lock.")
    return json.loads(run.stdout)


def initialize(runtime, workspace):
    state = cli(runtime, workspace, "init")
    require(state["status"] == "INITIALIZED" and state["sequence"] == 0
            and state["jobs"] == state["snapshots"] == [], f"{workspace.name}: expected an empty ledger.")
    database = workspace / "database/workbench.sqlite3"
    require(stat.S_ISREG(database.lstat().st_mode), "Expected a disposable SQLite database.")
    return state["head"]


def submit(runtime, workspace, command, head, request, exit_code=0):
    name = f"inbox/{command}-request.json"
    with (workspace / name).open("x", encoding="utf-8") as output:
        json.dump(dict(expected_head=head, actor="fictional_operator",
                       reason="Fictional backup and recovery drill", request=request), output)
    return cli(runtime, workspace, command, "--file", name, exit_code=exit_code)


def verify_payload(root, expected):
    entries = fingerprint(root)
    require(entries["."][2] is None, "Payload root is missing or is not a directory.")
    directories = sorted(name for name, entry in entries.items() if name != "." and entry[2] is None)
    files = {name: entry[2] for name, entry in entries.items() if entry[2] is not None}
    require(directories == DIRECTORIES and files == expected, "Payload directory inventory or file hashes differ.")


def verify_restore(workspace, job, binding, expected):
    job_id = job["job_id"]
    require(re.fullmatch(r"[0-9a-f]{32}", job_id) and job["status"] == "completed",
            "Expected a completed restore with a valid job ID.")
    result = job["result"]
    require(set(result) == set(binding) | {"receipt_sha256", "target"}
            and {key: result[key] for key in binding} == binding
            and result["target"] == f"restores/{job_id}", "Restore result differed from the snapshot binding.")
    target = workspace / "restores" / job_id
    require({path.name for path in target.iterdir()} == {"files", "RESTORED.json"},
            "Unexpected restore directory contents.")
    receipt = regular_bytes(target / "RESTORED.json")
    require(json.loads(receipt) == dict(format="outlands-restore-drill-v1", job_id=job_id, **binding)
            and sha256(receipt).hexdigest() == result["receipt_sha256"], "Restore receipt differs from its hash or binding.")
    verify_payload(target / "files", expected)


def registered_case(runtime, workspace, fixture, payloads, expected):
    head = initialize(runtime, workspace)
    source = workspace / "inbox/fictional-tree"
    for name in fixture["directories"]:
        (source / name).mkdir(parents=True)
    for name, data in payloads.items():
        (source / name).write_bytes(data)
    source_before = fingerprint(source)

    captured = submit(runtime, workspace, "snapshot", head,
                      dict(source="inbox/fictional-tree", exclusions=fixture["exclusions"], quiescent=True))
    job, result = captured["job"], captured["job"]["result"]
    snapshot_id = job["job_id"]
    require(re.fullmatch(r"[0-9a-f]{32}", snapshot_id) and job["status"] == "completed",
            "Expected a completed snapshot with a valid job ID.")
    package = workspace / "snapshots" / snapshot_id
    require({path.name for path in package.iterdir()} == {"files", "manifest.json", "COMMITTED.json"},
            "Unexpected snapshot package contents.")
    raw = regular_bytes(package / "manifest.json")
    pin = sha256(raw).hexdigest()
    counts = dict(file_count=len(FILES), directory_count=len(DIRECTORIES), total_bytes=42)
    binding = dict(snapshot_id=snapshot_id, manifest_sha256=pin, **counts)
    require(result == dict(target=f"snapshots/{snapshot_id}", excluded_count=1, **binding),
            "Snapshot result differs from the verified manifest.")
    require(json.loads(raw) == dict(format="outlands-full-snapshot-v1", snapshot_id=snapshot_id,
                                   source="inbox/fictional-tree", exclusions=["cache"], excluded=["cache"],
                                   directories=DIRECTORIES, files=expected, total_bytes=42),
            "Manifest differs from the exact seeded inventory.")
    require(json.loads(regular_bytes(package / "COMMITTED.json"))
            == dict(format="outlands-snapshot-commit-v1", **binding), "Commit marker differs from the manifest binding.")
    verify_payload(package / "files", expected)
    package_before = fingerprint(package)

    restored = submit(runtime, workspace, "restore", captured["head"], dict(snapshot_id=snapshot_id))
    require(restored["job"]["kind"] == "restore", "Expected a registered restore job.")
    verify_restore(workspace, restored["job"], binding, expected)
    ledger = cli(runtime, workspace, "overview")
    require(ledger["jobs"] == [job, restored["job"]] and ledger["unfinished_jobs"] == 0
            and [row["result"] for row in ledger["snapshots"]] == [result], "Registered ledger differed.")
    require(fingerprint(source) == source_before and fingerprint(package) == package_before,
            "The fictional source tree or snapshot package changed.")
    return package, binding


def imported_case(runtime, workspace, package, retained_pin, binding, expected, *, reject):
    head = initialize(runtime, workspace)
    source = "inbox/reviewed-snapshot"
    copied = workspace / source
    shutil.copytree(package, copied)
    require(fingerprint(copied) == fingerprint(package), "Copied package differs from the producer package.")
    copied_before = fingerprint(copied)
    pin = retained_pin.read_text(encoding="ascii").strip()
    require(pin == binding["manifest_sha256"], "The independently retained manifest pin changed.")
    if reject:
        pin = ("1" if pin[0] == "0" else "0") + pin[1:]

    output = submit(runtime, workspace, "restore-imported", head, dict(source=source, manifest_sha256=pin),
                    exit_code=2 if reject else 0)
    ledger = cli(runtime, workspace, "overview")
    require(ledger["snapshots"] == [] and ledger["unfinished_jobs"] == 0 and len(ledger["jobs"]) == 1
            and not any((workspace / "snapshots").iterdir()), "Import registered a snapshot or left unfinished work.")
    job = ledger["jobs"][0]
    require(job["kind"] == "restore_imported", "Expected an imported restore job.")
    if reject:
        require(output == {"error": MISMATCH} and job["status"] == "failed"
                and job["error"] == MISMATCH and job["result"] is None and not any((workspace / "restores").iterdir()),
                "Wrong pin failed to produce one failed job and zero restore directories.")
    else:
        require(output["job"] == job, "Imported restore response differs from its ledger entry.")
        verify_restore(workspace, job, binding, expected)
    require(fingerprint(copied) == copied_before, "The copied snapshot package changed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbench-dir", required=True, type=Path, help="Prepared public CLI source")
    args = parser.parse_args()
    raw = regular_bytes(FIXTURE)
    fixture = json.loads(raw)
    require(fixture["directories"] == ["cache", *DIRECTORIES]
            and set(fixture["files"]) == {*FILES, "cache/transient.txt"} and fixture["exclusions"] == ["cache"],
            "Unexpected seeded paths.")
    payloads = {name: value.encode("utf-8") for name, value in fixture["files"].items()}
    expected = {name: file_record(payloads[name]) for name in FILES}
    require(sum(record["bytes"] for record in expected.values()) == 42, "Unexpected seeded byte count.")
    with TemporaryDirectory(prefix="backup-recovery-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        stage_runtime(args.workbench_dir.resolve(strict=True), runtime)
        runtime_before = fingerprint(runtime)
        package, binding = registered_case(runtime, scratch / "producer", fixture, payloads, expected)
        package_before = fingerprint(package)
        retained_pin = scratch / "reviewed-manifest.sha256"
        retained_pin.write_text(binding["manifest_sha256"] + "\n", encoding="ascii")
        imported_case(runtime, scratch / "import", package, retained_pin, binding, expected, reject=False)
        imported_case(runtime, scratch / "wrong-pin", package, retained_pin, binding, expected, reject=True)
        require(fingerprint(package) == package_before and fingerprint(runtime) == runtime_before,
                "The producer package or staged runtime changed.")
    require(not scratch.exists(), "Disposable runtime and SQLite workspaces were left behind.")
    require(sha256(regular_bytes(FIXTURE)).digest() == sha256(raw).digest(), "The fixture hash changed.")
    print(json.dumps({
        "result": "PASS",
        "registered_restore": {"files": expected, "directories": DIRECTORIES, "total_bytes": 42, "excluded": ["cache"]},
        "independent_restore": {"completed_jobs": 1, "registered_snapshots": 0, "exact_file_hashes": True},
        "wrong_manifest_pin": {"error": MISMATCH, "failed_jobs": 1, "restore_directories": 0},
        "manifest_and_receipts_verified": True, "source_and_fixtures_unchanged": True,
        "disposable_workspaces_cleaned": True,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
