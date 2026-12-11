"""Verify copies of a disposable Restic repository using a frozen source manifest."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import subprocess
import tempfile


SEED = Path(__file__).with_name("seed.json")
PROJECT = "silver-quay"
BLOCK_SIZE = 1024 * 1024


def fingerprint(path):
    size = 0
    digest = sha256()
    with path.open("rb") as source:
        while block := source.read(BLOCK_SIZE):
            size += len(block)
            digest.update(block)
    return size, digest.hexdigest()


def inventory(root):
    """Inventory regular files by relative path, including size and SHA-256."""
    files = {}

    def visit(directory):
        for path in directory.iterdir():
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                visit(path)
            elif stat.S_ISREG(mode):
                files[path.relative_to(root).as_posix()] = fingerprint(path)
            else:
                raise ValueError("Repository entries must be regular files or directories.")

    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError("Expected a repository directory.")
    visit(root)
    return files


def verify_copy(expected, target):
    observed = inventory(target)
    shared = expected.keys() & observed.keys()
    findings = {
        "missing": len(expected.keys() - observed.keys()),
        "unexpected": len(observed.keys() - expected.keys()),
        "size_mismatches": sum(expected[name][0] != observed[name][0] for name in shared),
        "digest_mismatches": sum(expected[name][1] != observed[name][1] for name in shared),
    }
    return {"status": "rejected" if any(findings.values()) else "verified", **findings}


def run_restic(restic, lab, *args):
    result = subprocess.run(
        [
            restic, "--repo", lab / "repository",
            "--password-file", lab / "repository-password", "--no-cache", *args,
        ],
        cwd=lab, env={"HOME": str(lab / "empty-home"), "PATH": os.defpath,
                      "LC_ALL": "C", "TZ": "UTC"},
        stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
    )
    if result.returncode != 0:
        raise SystemExit(f"Restic {args[0]} returned {result.returncode}; expected 0.")


def replay(restic, lab, seed):
    (lab / "empty-home").mkdir()
    project = lab / PROJECT
    project.mkdir()
    (project / "ledger.txt").write_text(seed["ledger"], encoding="utf-8")
    (project / "note.txt").write_text(seed["note"], encoding="utf-8")
    password = lab / "repository-password"
    password.touch(mode=0o600, exist_ok=False)
    password.write_text(secrets.token_hex(24) + "\n", encoding="ascii")

    run_restic(restic, lab, "init", "--repository-version", "2")
    run_restic(restic, lab, "backup", "--host", PROJECT, "--time", seed["snapshot_time"], PROJECT)
    run_restic(restic, lab, "check", "--read-data")
    password.unlink()

    source = lab / "repository"
    expected = inventory(source)
    packs = sorted(name for name in expected if name.startswith("data/"))
    if not packs or any(name.startswith("locks/") for name in expected):
        raise SystemExit("Expected a quiescent fixture repository with at least one data pack.")
    selected_pack = packs[0]

    intact = lab / "intact"
    incomplete = lab / "incomplete"
    corrupted = lab / "corrupted"
    for target in (intact, incomplete, corrupted):
        shutil.copytree(source, target)

    (incomplete / selected_pack).unlink()
    altered = corrupted / selected_pack
    with altered.open("r+b") as output:
        first = output.read(1)
        if not first:
            raise SystemExit("Expected a nonempty data pack.")
        output.seek(0)
        output.write(bytes([first[0] ^ 1]))

    results = {
        "verified_copy": verify_copy(expected, intact),
        "incomplete_copy": verify_copy(expected, incomplete),
        "same_size_corruption": verify_copy(expected, corrupted),
    }
    if inventory(source) != expected:
        raise SystemExit("The disposable source repository changed during replay.")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restic", required=True, type=Path, help="path to the Restic executable")
    args = parser.parse_args()
    try:
        restic = args.restic.resolve(strict=True)
        seed = json.loads(SEED.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="restic-copy-replay-", dir="/tmp") as scratch:
            results = replay(restic, Path(scratch), seed)
    except (OSError, KeyError, TypeError, ValueError, subprocess.TimeoutExpired):
        raise SystemExit("Replay failed while preparing or checking the fictional repository.") from None

    passed = results == seed["expected"]
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": results}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
