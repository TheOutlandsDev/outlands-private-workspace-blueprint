#!/usr/bin/env python3
"""Replay good, older and restored fictional saves through a loopback service."""

from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path
from subprocess import PIPE, Popen
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
HEALTH = {"status": 200, "body": {"status": "running"}}


def seed_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"


def verified_bytes(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError("Fictional save digest did not match its seeded value.")
    return data


def restore_snapshot(snapshot, active, digest):
    data = verified_bytes(snapshot, digest)
    staged = active.with_name("restore.pending")
    # All three paths belong to this disposable case.
    with staged.open("xb") as file:
        file.write(data)
    try:
        verified_bytes(staged, digest)
        staged.replace(active)
    finally:
        staged.unlink(missing_ok=True)
    verified_bytes(active, digest)


def launch_and_probe(active, desired, expected, http):
    argv = [sys.executable, "-I", "-B", str(HERE / "service.py"), str(active), str(desired)]
    port = None
    with Popen(argv, stdout=PIPE, text=True) as process:
        try:
            port = http["startup_port"](process)
            health = http["request"](port, "/healthz", HEALTH)
            readiness = http["request"](port, "/readyz", expected)
        finally:
            http["stop"](process)
            if port is not None:
                http["require_closed"](port)
    return {"health": health, "readiness": readiness, "listener_closed": True}


def replay(seed, scratch):
    http = run_path(str(HERE.parent / "python-service-readiness" / "replay.py"))
    expected = seed["expected"]
    desired = scratch / "expected.json"
    desired.write_bytes(seed_bytes(expected))
    snapshot = scratch / "snapshot.json"
    snapshot.write_bytes(seed_bytes(seed["snapshot"]))
    current = verified_bytes(snapshot, expected["sha256"])
    older = seed_bytes(seed["older_save"])
    if sha256(older).hexdigest() != seed["older_sha256"]:
        raise ValueError("Older fictional save digest did not match its seeded value.")

    ready = {"status": 200, "body": {"ready": True, "loaded": expected}}
    older_identity = {key: seed["older_save"][key] for key in ("world", "checkpoint")}
    older_identity["sha256"] = seed["older_sha256"]
    stale = {"status": 503, "body": {"ready": False, "reason": "checkpoint_mismatch",
                                    "loaded": older_identity, "expected": expected}}

    active = scratch / "active.json"
    active.write_bytes(current)
    normal = launch_and_probe(active, desired, ready, http)
    active.write_bytes(older)
    wrong = launch_and_probe(active, desired, stale, http)
    before = launch_and_probe(active, desired, stale, http)
    restore_snapshot(snapshot, active, expected["sha256"])
    after = launch_and_probe(active, desired, ready, http)
    if verified_bytes(snapshot, expected["sha256"]) != current or verified_bytes(active, expected["sha256"]) != current:
        raise ValueError("Fictional snapshot or restored bytes changed during verification.")
    return {
        "expected_save": normal,
        "older_save": wrong,
        "recovered_save": {"before_restore": before, "after_restart": after,
                           "snapshot_unchanged": True, "restored_bytes_match": True},
    }


def main():
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="game-save-replay-") as directory:
        scratch = Path(directory)
        cases = replay(seed, scratch)
    if scratch.exists():
        raise SystemExit("Fictional game service scratch remains after cleanup.")
    print(json.dumps({"result": "PASS", "cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
