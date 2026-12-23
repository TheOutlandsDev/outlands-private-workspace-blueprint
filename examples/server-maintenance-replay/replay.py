#!/usr/bin/env python3
"""Replay three fictional restart requests through the pinned public planner."""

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
    "maintenance.py": (11752, "128556e5cf712ba3c3c1d9ca372a34c6cd1df7bf99845524819368ae637cbcf5"),
    "maintenance_windows.py": (11054, "a68f9aac8df6fc299fddd62c63d253ce3fbec6595c8aabb60ea9e54b3ff1df27"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "THIRD-PARTY-NOTICES.md": (1086, "5bff9845039a60cf56673687d33156fbf17862d205c2e8f158d566dc3ce36408"),
}
CASES = {
    "ready-to-plan": ("PLAN_READY", [
        "notify",
        "request_save",
        "request_stop",
        "verify_stopped",
        "refresh_backup",
        "verify_backup_pin",
        "start",
        "verify_new_instance",
        "verify_fresh_readiness",
    ]),
    "stale-observation": ("OBSERVATION_STALE_OR_MISSING", []),
    "unverified-backup": ("VERIFIED_BACKUP_REQUIRED", []),
}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(raw):
    return sha256(raw).hexdigest()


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
            raw = handle.read(size + 1)
        require(len(raw) == size and digest(raw) == expected_digest,
                f"Pinned public maintenance file did not match: {name}")
        (runtime / name).write_bytes(raw)


def replay(checker):
    fixtures_before = fingerprint(FIXTURES)
    names = {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == names | {"."}, "Unexpected fixture inventory.")
    raw = {case: (FIXTURES / f"{case}.json").read_bytes() for case in CASES}
    requests = {case: json.loads(data) for case, data in raw.items()}
    ready = requests["ready-to-plan"]
    require(ready == dict(action="restart", state="running", players=0, observation_age_seconds=300,
                          maximum_age_seconds=300, cooldown_remaining_seconds=0, previous_attempt="completed",
                          target_verified=True, backup_verified=True), "Unexpected baseline request.")
    require(requests["stale-observation"] == dict(ready, observation_age_seconds=301),
            "The stale fixture must change just the observation age.")
    require(requests["unverified-backup"] == dict(ready, backup_verified=False),
            "The unverified fixture must change just the backup flag.")

    results = {}
    with TemporaryDirectory(prefix="server-maintenance-replay-") as folder:
        scratch = Path(folder).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        stage_runtime(checker, runtime)
        inputs.mkdir()
        for case, data in raw.items():
            (inputs / f"{case}.json").write_bytes(data)

        staged_before = fingerprint(scratch)
        for case, (status, steps) in CASES.items():
            path = inputs / f"{case}.json"
            run = subprocess.run(
                [sys.executable, "-I", "-B", str(runtime / "maintenance.py"), "plan", "--input", str(path)],
                cwd=scratch, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(scratch) == staged_before and fingerprint(FIXTURES) == fixtures_before,
                    f"{case}: planner changed files.")
            require(run.returncode == 0 and not run.stderr, f"{case}: unexpected exit or stderr.")
            report = json.loads(run.stdout)
            require(type(report) is dict and report.get("execution_performed") is False,
                    f"{case}: execution_performed must be false.")
            expected = dict(status=status, action="restart", steps=steps, execution_performed=False)
            require(report == expected, f"{case}: unexpected plan report.")
            results[case] = dict(exit_code=run.returncode, report=report)

    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(result="PASS", cases=results, execution_performed=False,
                fixture_hashes_unchanged=True, staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-dir", type=Path, required=True,
                        help="Directory containing the pinned public Server Maintenance Planner")
    args = parser.parse_args()
    print(json.dumps(replay(args.checker_dir), indent=2))


if __name__ == "__main__":
    main()
