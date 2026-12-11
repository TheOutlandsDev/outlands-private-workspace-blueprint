"""Restore two fictional Restic snapshots and check password rejection."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile


PROJECT = "paper-harbor"
SEED = Path(__file__).with_name("seed.json")
WRONG_PASSWORD_EXIT = 12


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def run_restic(restic, lab, *args, password="repository-password", expected=0):
    result = subprocess.run(
        [
            restic, "--repo", lab / "repository", "--password-file", lab / password,
            "--no-cache", *args,
        ],
        cwd=lab, env={"HOME": str(lab / "empty-home"), "PATH": os.defpath,
                      "LC_ALL": "C", "TZ": "UTC"},
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
    )
    require(result.returncode == expected,
            f"Restic {args[0]} returned {result.returncode}; expected {expected}.")
    return result.stdout


def backup(restic, lab, timestamp):
    output = run_restic(restic, lab, "backup", "--json", "--time", timestamp,
                        "--host", PROJECT, PROJECT)
    records = [json.loads(line) for line in output.splitlines()]
    summaries = [record for record in records if record.get("message_type") == "summary"]
    require(len(summaries) == 1, "Expected one Restic backup summary.")
    snapshot = summaries[0]["snapshot_id"]
    require(re.fullmatch(r"[0-9a-f]{64}", snapshot), "Expected a full Restic snapshot ID.")
    return snapshot


def verify_restore(target, expected):
    entries = {path.relative_to(target).as_posix(): path for path in target.rglob("*")}
    filenames = {f"{PROJECT}/{name}": digest for name, digest in expected.items()}
    require(set(entries) == {PROJECT, *filenames}, "Restored paths differ from the fixture.")
    require(not any(path.is_symlink() for path in entries.values()), "Unexpected restored symlink.")
    require(entries[PROJECT].is_dir(), "Missing restored project directory.")
    for name, digest in filenames.items():
        path = entries[name]
        require(path.is_file() and sha256(path.read_bytes()).hexdigest() == digest,
                "Restored file hash differs from the fixture.")


def replay(restic, lab, seed):
    (lab / "empty-home").mkdir()
    project = lab / PROJECT
    project.mkdir()
    for name, prefix in (("repository-password", "valid-"), ("wrong-password", "invalid-")):
        path = lab / name
        path.touch(mode=0o600, exist_ok=False)
        path.write_text(prefix + secrets.token_hex(24) + "\n", encoding="ascii")

    beacon = project / "beacon.txt"
    note = project / "retired-note.txt"
    beacon.write_bytes(seed["original_beacon"].encode("utf-8"))
    note.write_bytes(seed["original_note"].encode("utf-8"))
    run_restic(restic, lab, "init", "--repository-version", "2")
    original = backup(restic, lab, "2025-04-01 00:00:00")

    beacon.write_bytes(seed["revised_beacon"].encode("utf-8"))
    note.unlink()
    revised = backup(restic, lab, "2025-04-02 00:00:00")
    require(original != revised, "Expected two distinct snapshots.")
    run_restic(restic, lab, "check", "--read-data")

    latest_target = lab / "restore-latest"
    latest_target.mkdir()
    run_restic(restic, lab, "restore", "latest", "--verify", "--target", latest_target)
    verify_restore(latest_target, seed["latest_sha256"])
    print("PASS latest snapshot: one revised file matched its expected SHA-256.")

    original_target = lab / "restore-original"
    original_target.mkdir()
    run_restic(restic, lab, "restore", original, "--verify", "--target", original_target)
    verify_restore(original_target, seed["original_sha256"])
    print("PASS original snapshot: both original files matched, including the deleted note.")

    denied_target = lab / "restore-denied"
    denied_target.mkdir()
    run_restic(restic, lab, "restore", original, "--target", denied_target,
               password="wrong-password", expected=WRONG_PASSWORD_EXIT)
    require(not any(denied_target.iterdir()), "Wrong-password restore wrote to the target.")
    print("PASS wrong password: Restic returned 12 and the restore target stayed empty.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restic", required=True, type=Path, help="path to the Restic executable")
    args = parser.parse_args()
    try:
        restic = args.restic.resolve(strict=True)
        seed = json.loads(SEED.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="restic-recovery-", dir="/tmp") as scratch:
            replay(restic, Path(scratch).resolve(), seed)
    except (OSError, KeyError, TypeError, ValueError, subprocess.TimeoutExpired):
        raise SystemExit("Replay failed while preparing the fixture or running Restic.") from None
    print("PASS Restic snapshot recovery: 3/3 cases.")


if __name__ == "__main__":
    main()
