#!/usr/bin/env python3
"""Check a fictional release preflight without applying the plan."""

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
    "THIRD-PARTY-NOTICES.md": (1200, "cf97811300408896796a858c4a4b339562253c5f36a0556b26130ebafa9cecc2"),
    "preflight.py": (20635, "05cd2a2794ea51913b92c40845b9cdcf607d57f62e476f694e32f128f35b9ab3"),
    "preflight_windows.py": (16572, "71fe89d833819676b4629223d4ea26f67e906839e67f122dbbc1e0c380eb349e"),
}
CONTROL_PINS = {
    "launcher": "7c834bf10d52821fbbae8ebb880707c49658ef878d64a0a25be3328a4fa479e6",
    "manifest": "402bd4c1839da18636b6183d3ed070ddb61a07b1e19f1968883f9e0dc70a1f83",
    "unlisted-launcher": "e94e81c6e1c90efda0c30181035fb296cb9c4bb48e2e1fc21741c0221d1f9f54",
}
RECOVERY = [
    "Confirm a maintenance window and application-consistent stopped state independently.",
    "Make and verify a private backup; retain its manifest digest separately.",
    "Review this plan and recheck both trees before applying changes with another tool.",
    "Verify the resulting candidate version before starting the application.",
    "If recovery is needed, restore the verified backup to a new directory and review it before switching.",
]


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(raw):
    return sha256(raw).hexdigest()


def canonical_json(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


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
                f"Pinned public preflight file did not match: {name}")
        (runtime / name).write_bytes(raw)


def stage_files(folder, files):
    folder.mkdir()
    for name, raw in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


def metadata(raw):
    return dict(size=len(raw), sha256=digest(raw)) if raw is not None else None


def plan_report(candidate, current):
    actions = {
        "bin/duct-check.py": "REPLACE",
        "data/readings.csv": "ADD",
        "docs/notes.txt": "UNCHANGED",
    }
    return dict(
        schema_version=1, operation="plan", execution_performed=False,
        manifest_sha256=CONTROL_PINS["manifest"], counts={"ADD": 1, "REPLACE": 1, "UNCHANGED": 1},
        files=[dict(path=name, action=action, expected=metadata(candidate[name]), current=metadata(current.get(name)))
               for name, action in actions.items()],
        unlisted_current_files="NOT_INSPECTED_OR_SELECTED", recovery=RECOVERY,
    )


def launcher_report():
    return dict(
        schema_version=1, operation="launcher-check", execution_performed=False,
        manifest_sha256=CONTROL_PINS["manifest"], launch_spec_sha256=CONTROL_PINS["launcher"],
        argument_count=1, executable_listed_and_verified=True, working_directory_exists=True,
        runtime_acceptance="NOT_TESTED",
    )


def check_cli(label, runtime, protected, destination, args, expected):
    before = [fingerprint(root) for root in protected]
    reports_before = fingerprint(destination.parent)
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(runtime / "preflight.py"), *args, "--report", str(destination)],
        cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
    )
    require([fingerprint(root) for root in protected] == before, f"{label}: protected inputs changed.")
    success = "operation" in expected
    exit_code = 0 if success else 2
    require(result.returncode == exit_code and not result.stderr, f"{label}: unexpected exit or stderr.")
    reports_after = fingerprint(destination.parent)
    report = None
    if success:
        output = reports_after.pop(destination.name, None)
        require(output is not None and stat.S_ISREG(output[2]), f"{label}: expected a new report.")
        report = json.loads(destination.read_bytes())
        require(canonical_json(report) == canonical_json(expected),
                f"{label}: report did not match.")
        expected_summary = dict(status="VERIFIED", **{key: value for key, value in expected.items()
                                                      if key not in {"files", "recovery"}})
        reports_after.pop(".")
        reports_before.pop(".")
    else:
        expected_summary = expected
    require(reports_after == reports_before, f"{label}: unexpected output changes.")
    summary = json.loads(result.stdout)
    require(canonical_json(summary) == canonical_json(expected_summary), f"{label}: summary did not match.")
    return dict(exit_code=exit_code, summary=summary, report=report)


def selected(operation, candidate, controls):
    return [operation, "--candidate", str(candidate), "--manifest", str(controls / "manifest.json"),
            "--manifest-sha", CONTROL_PINS["manifest"]]


def launcher_args(candidate, controls, spec):
    return [*selected("launcher-check", candidate, controls),
            "--spec", str(controls / f"{spec}.json"), "--spec-sha", CONTROL_PINS[spec]]


def replay(source):
    fixture_state = fingerprint(FIXTURES)
    require(fixture_state.keys() == {".", "files.json", "controls.json"}, "Unexpected fixture files.")
    data = json.loads((FIXTURES / "files.json").read_bytes())
    declarations = json.loads((FIXTURES / "controls.json").read_bytes())
    require(declarations.keys() == CONTROL_PINS.keys(), "Unexpected control fixtures.")
    candidate = {name: raw.encode("ascii") for name, raw in data["candidate"].items()}
    current = {name: raw.encode("ascii") for name, raw in data["current"].items()}
    require(data["changed_file"] == "bin/duct-check.py", "Unexpected changed artifact.")
    changed = dict(candidate)
    changed["bin/duct-check.py"] = data["changed_bytes"].encode("ascii")
    original, altered = candidate["bin/duct-check.py"], changed["bin/duct-check.py"]
    require(len(original) == len(altered) and sum(a != b for a, b in zip(original, altered)) == 1,
            "The changed candidate must differ by one byte.")
    require(declarations["unlisted-launcher"] == dict(declarations["launcher"], executable="bin/not-listed.py")
            and "bin/not-listed.py" not in candidate, "Unexpected unlisted launcher fixture.")

    with TemporaryDirectory(prefix="release-preflight-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime, controls, reports = (scratch / name for name in ("runtime", "controls", "reports"))
        candidate_dir, changed_dir, current_dir = (scratch / name for name in ("candidate", "changed-candidate", "current"))
        reports.mkdir()
        stage_runtime(source, runtime)
        stage_files(candidate_dir, candidate)
        stage_files(changed_dir, changed)
        stage_files(current_dir, current)
        control_files = {}
        for name, value in declarations.items():
            raw = canonical_json(value)
            require(digest(raw) == CONTROL_PINS[name], f"Seeded control pin did not match: {name}")
            control_files[f"{name}.json"] = raw
        stage_files(controls, control_files)
        protected = (candidate_dir, changed_dir, current_dir, controls, runtime, FIXTURES)

        plan = check_cli(
            "verified-plan", runtime, protected, reports / "plan.json",
            [*selected("plan", candidate_dir, controls), "--current", str(current_dir)], plan_report(candidate, current),
        )
        launcher = check_cli(
            "verified-launcher", runtime, protected, reports / "launcher.json",
            launcher_args(candidate_dir, controls, "launcher"), launcher_report(),
        )
        mismatch = check_cli(
            "changed-candidate", runtime, protected, reports / "changed-plan.json",
            [*selected("plan", changed_dir, controls), "--current", str(current_dir)],
            dict(status="ERROR", code="CANDIDATE_MISMATCH", execution_performed=False),
        )
        unlisted = check_cli(
            "unlisted-target", runtime, protected, reports / "unlisted-target.json",
            launcher_args(candidate_dir, controls, "unlisted-launcher"),
            dict(status="ERROR", code="EXECUTABLE_NOT_IN_MANIFEST", execution_performed=False),
        )

    require(fingerprint(FIXTURES) == fixture_state, "The replay changed its fixtures.")
    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(
        result="PASS", cases={"verified-update-plan": dict(plan=plan, launcher=launcher),
                              "changed-candidate": mismatch, "unlisted-launcher-target": unlisted},
        candidate_unchanged=True, changed_candidate_unchanged=True, current_unchanged=True,
        fixtures_unchanged=True, scratch_removed=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-dir", type=Path, required=True,
                        help="Directory containing the pinned public Release Preflight files")
    args = parser.parse_args()
    print(json.dumps(replay(args.checker_dir), indent=2))


if __name__ == "__main__":
    main()
