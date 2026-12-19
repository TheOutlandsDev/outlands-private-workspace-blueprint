"""Recover a fictional activation receipt after the installer process exits."""

from contextlib import closing
from hashlib import sha256
import json
from multiprocessing import get_context
import os
from pathlib import Path
from runpy import run_path
import sqlite3
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
INSTALL_EXAMPLE = HERE.parent / "coding-jobs-multifile-rollback"
STOPPED_EXIT = 73
SCHEMA = """
CREATE TABLE intents (
    job_id TEXT PRIMARY KEY NOT NULL,
    baseline_sha256 TEXT NOT NULL,
    candidate_sha256 TEXT NOT NULL
);
CREATE TABLE decisions (
    job_id TEXT PRIMARY KEY NOT NULL REFERENCES intents (job_id),
    outcome TEXT NOT NULL CHECK (outcome IN (
        'INTERRUPTED_BEFORE_ACTIVATION', 'RECOVERED_COMPLETION', 'HELD_CONFLICT'
    )),
    manifest_sha256 TEXT,
    CHECK ((outcome = 'HELD_CONFLICT') = (manifest_sha256 IS NULL))
);
"""


def connect(root):
    database = sqlite3.connect(root / "journal.sqlite3")
    database.execute("PRAGMA foreign_keys = ON")
    return closing(database)


def release_tools():
    installer = run_path(str(INSTALL_EXAMPLE / "replay.py"))
    verifier = run_path(str(HERE.parent / "release-manifest" / "verify_release.py"))
    return installer, verifier


def install_until_stop(root, job_id, stop_after_activation):
    installer, verifier = release_tools()
    seed = json.loads((INSTALL_EXAMPLE / "seed.json").read_text(encoding="utf-8"))
    manifests = installer["prepare_baseline"](root, verifier, seed)
    digests = [sha256(manifests[name].read_bytes()).hexdigest() for name in ("baseline", "candidate")]
    with connect(root) as database:
        database.executescript(SCHEMA)
        with database:
            database.execute("INSERT INTO intents VALUES (?, ?, ?)", (job_id, *digests))
    if stop_after_activation:
        installer["install"](root, verifier, manifests, seed["contents"]["candidate"], after_write=None)
    os._exit(STOPPED_EXIT)


def verify_active(root, approved, verifier):
    try:
        active = (root / "current").readlink().as_posix()
        if active not in approved:
            return None
        manifest = root / f"{active}.json"
        if sha256(manifest.read_bytes()).hexdigest() != approved[active]:
            return None
        verifier["verify"](manifest, root / active)
    except (OSError, ValueError, verifier["ReleaseError"]):
        return None
    return active


def recover(root, job_id):
    _, verifier = release_tools()
    with connect(root) as database, database:
        database.execute("BEGIN IMMEDIATE")
        intent = database.execute("""
            SELECT baseline_sha256, candidate_sha256 FROM intents WHERE job_id = ?
        """, (job_id,)).fetchone()
        if intent is None:
            raise RuntimeError("MISSING_INSTALL_INTENT")
        if database.execute("SELECT 1 FROM decisions WHERE job_id = ?", (job_id,)).fetchone():
            return
        approved = dict(zip(("baseline", "candidate"), intent))
        active = verify_active(root, approved, verifier)
        outcome = {
            "baseline": "INTERRUPTED_BEFORE_ACTIVATION",
            "candidate": "RECOVERED_COMPLETION",
            None: "HELD_CONFLICT",
        }[active]
        database.execute("INSERT INTO decisions VALUES (?, ?, ?)", (job_id, outcome, approved.get(active)))


def run_process(target, *args, expected_exit=0):
    process = get_context("fork").Process(target=target, args=args)
    process.start()
    process.join(10)
    if process.is_alive():
        process.kill()
        process.join()
        raise SystemExit("FAIL: replay child timed out")
    if process.exitcode != expected_exit:
        raise SystemExit(f"FAIL: unexpected exit from {target.__name__}: {process.exitcode}")
    process.close()


def ledger_snapshot(root):
    with connect(root) as database:
        decisions = [
            {"job_id": job, "outcome": outcome, "manifest_sha256": digest}
            for job, outcome, digest in database.execute(
                "SELECT job_id, outcome, manifest_sha256 FROM decisions ORDER BY job_id"
            )
        ]
        return {
            "intents": database.execute("SELECT count(*) FROM intents").fetchone()[0],
            "decisions": decisions,
            "completion_receipts": sum(row["outcome"] == "RECOVERED_COMPLETION" for row in decisions),
        }


def release_snapshot(root):
    files = {}
    for directory in (root / "baseline", root / "candidate"):
        if directory.exists():
            for path in directory.iterdir():
                files[path.relative_to(root).as_posix()] = sha256(path.read_bytes()).hexdigest()
    return (root / "current").readlink().as_posix(), files


def run_case(root, case, job_id):
    root.mkdir()
    run_process(install_until_stop, root, job_id, case["stop_after_activation"], expected_exit=STOPPED_EXIT)
    if case.get("edit"):
        path = root / "candidate" / "dispatch-mode.txt"
        replacement = case["edit"].encode("utf-8")
        original = path.read_bytes()
        if len(replacement) != len(original) or replacement == original:
            raise SystemExit("FAIL: fixture requires a same-size edit")
        path.write_bytes(replacement)
    before = ledger_snapshot(root)
    release = release_snapshot(root)
    run_process(recover, root, job_id)
    first = ledger_snapshot(root)
    run_process(recover, root, job_id)
    retry = ledger_snapshot(root)
    result = {
        "active_release": release[0],
        "completion_before_recovery": before["completion_receipts"],
        "decision_rows_before_recovery": len(before["decisions"]),
        "ledger_after_recovery": first,
        "retry_unchanged": retry == first,
        "release_unchanged": release_snapshot(root) == release,
    }
    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="coding-jobs-activation-") as directory:
        scratch = Path(directory)
        cases = [run_case(scratch / str(index), case, seed["job_id"])
                 for index, case in enumerate(seed["cases"], start=1)]
    if scratch.exists():
        raise SystemExit("FAIL: activation recovery scratch directory remains")
    print(json.dumps({"cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
