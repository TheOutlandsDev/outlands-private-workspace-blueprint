#!/usr/bin/env python3
"""Replay fictional availability incidents against the pinned public tracker."""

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
    "availability_tracker/__init__.py": (53, "6485c536c6c7ac941a83dab1544b52b3a664954cbaadc0af641aec95b46efa4c"),
    "availability_tracker/__main__.py": (4946, "bcbaa07d2adf789d80a0764a7509f6a32984663a3c37e63c2734c18a61d119c1"),
    "availability_tracker/tracker.py": (2812, "35f798bac2c61dcac68697f477f66c802aed7b32147e3a28575c1d2a9515e740"),
}
FIXTURE_NAMES = ("optional-check-fails", "incident-recovery", "repeated-observation")
STARTED_AT = "2042-06-08T11:00:00Z"
RECOVERED_AT = "2042-06-08T11:07:00Z"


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
                f"Pinned public tracker file did not match: {name}")
        target = runtime / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def run_tracker(runtime, observations, state=None):
    command = [sys.executable, "-E", "-s", "-B", "-m", "availability_tracker",
               "--observations", str(observations)]
    if state is not None:
        command.extend(("--state", str(state)))
    return subprocess.run(command, cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)


def expect_report(run, expected, label):
    require(run.returncode == 0 and not run.stderr, f"{label}: unexpected exit status or stderr.")
    actual = json.loads(run.stdout)
    require(actual == expected, f"{label}: tracker report did not match the seeded result.")
    return actual


def expected_state(previous, current, at, active=None):
    return {
        "schemaVersion": 1,
        "previousOverall": current,
        "previousObservedAt": at,
        "activeIncident": active,
        "lastTransition": {"from": previous, "to": current, "at": at},
    }


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    expected_entries = {"."} | {f"{name}.json" for name in FIXTURE_NAMES}
    require(fixtures_before.keys() == expected_entries, "Expected exactly three fictional fixtures.")
    drafts = {name: (FIXTURES / f"{name}.json").read_bytes() for name in FIXTURE_NAMES}
    start, offline, recovery = json.loads(drafts["incident-recovery"])
    observations = {
        "optional-check-fails": drafts["optional-check-fails"],
        "incident-start": json.dumps([start]).encode("ascii"),
        "incident-continuation": json.dumps([offline, recovery]).encode("ascii"),
        "repeated-observation": drafts["repeated-observation"],
    }

    with TemporaryDirectory(prefix="service-availability-incident-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        state_dir = scratch / "state"
        inputs.mkdir()
        state_dir.mkdir()
        stage_runtime(source, runtime)
        for name, raw in observations.items():
            (inputs / f"{name}.json").write_bytes(raw)
        immutable = {path: fingerprint(path) for path in (FIXTURES, runtime, inputs)}
        state = state_dir / "availability.json"

        def run_case(name, state_path=None):
            run = run_tracker(runtime, inputs / f"{name}.json", state_path)
            require(all(fingerprint(path) == before for path, before in immutable.items()),
                    f"{name}: a fixture, staged input, or tracker file changed.")
            require(set(scratch.iterdir()) == {runtime, inputs, state_dir}
                    and set(state_dir.iterdir()) == ({state} if state_path else set()),
                    f"{name}: unexpected scratch files or missing saved state.")
            return run

        online = expected_state("unknown", "online", "2042-06-08T10:00:00Z")
        optional = expect_report(run_case("optional-check-fails"),
                                 dict(state=online, completedIncidents=[]), "optional check")

        active = dict(startedAt=STARTED_AT, initialState="degraded", worstState="degraded")
        degraded = expected_state("unknown", "degraded", STARTED_AT, active)
        opened = expect_report(run_case("incident-start", state),
                               dict(state=degraded, completedIncidents=[]), "incident start")
        require(json.loads(state.read_bytes()) == degraded, "Saved degraded state differed from the report.")

        completed = dict(active, worstState="offline", recoveredAt=RECOVERED_AT, durationSeconds=420)
        recovered_state = expected_state("offline", "online", RECOVERED_AT)
        recovered = expect_report(run_case("incident-continuation", state),
                                  dict(state=recovered_state, completedIncidents=[completed]), "incident recovery")
        require(json.loads(state.read_bytes()) == recovered_state, "Saved recovery state differed from the report.")

        before_rejection = fingerprint(state_dir)
        state_hash = digest(state.read_bytes())
        rejected = run_case("repeated-observation", state)
        error = b"error: observation times must increase\n"
        require(rejected.returncode == 2 and not rejected.stdout and rejected.stderr == error,
                "A repeated observation did not produce the expected refusal.")
        require(fingerprint(state_dir) == before_rejection, "Rejected observation modified saved state.")
        rejection = dict(exit_code=2, diagnostic=error.decode("ascii").strip(), state_unchanged=True,
                         state_sha256=state_hash)

    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(
        result="PASS", cases={
            "optional-check-fails": optional,
            "incident-recovery": dict(opened=opened, recovered=recovered),
            "repeated-observation": rejection,
        },
        fixtures_unchanged=True, state_unchanged_on_rejection=True, scratch_removed=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tracker-dir", type=Path, required=True,
                        help="Directory containing the pinned public tracker files")
    args = parser.parse_args()
    print(json.dumps(replay(args.tracker_dir), indent=2))


if __name__ == "__main__":
    main()
