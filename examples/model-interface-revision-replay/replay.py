#!/usr/bin/env python3
"""Replay exact reports from the pinned public model interface checker."""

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
    "revisions.py": (3148, "527d5b08f121ac59401341b600695cfe9e9ebf1fba181d2cacc0fffb18135b34"),
    "model_core.py": (2660, "d7dc02b4f6dc42c66d9512b49de922c49d5eb27dbc823dd913fc0a0fedc698b1"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (539, "741459101819e5316158a1c10cb0092a48a9b4dcdb972d4818d17892113eb721"),
}
CASES = ("optional-input", "output-width-change", "stale-candidate-pin")


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(data):
    return sha256(data).hexdigest()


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
            data = handle.read(size + 1)
        require(len(data) == size and digest(data) == expected_digest,
                f"Pinned public checker file did not match: {name}")
        (runtime / name).write_bytes(data)


def manifest_digest(manifest):
    normalized = {
        **manifest,
        **{key: sorted(manifest[key], key=lambda item: item["id"]) for key in ("symbols", "inputs", "outputs")},
    }
    return digest(canonical_json(normalized))


def expected_report(case, raw):
    request = json.loads(raw)
    baseline_pin = manifest_digest(request["baseline"])
    candidate_pin = manifest_digest(request["candidate"])
    require(baseline_pin == request["baseline_sha256"], f"{case}: incorrect seeded baseline pin.")
    if case == "stale-candidate-pin":
        require(candidate_pin != request["candidate_sha256"], "Expected a stale candidate pin.")
        return dict(status="ERROR", code="MANIFEST_PIN_INVALID")

    require(candidate_pin == request["candidate_sha256"], f"{case}: incorrect seeded candidate pin.")
    changed = case == "output-width-change"
    issues = [dict(side="outputs", port="probabilities", code="SHAPE_CHANGED")] if changed else []
    return dict(
        format="outlands-model-interface-revision-v1",
        status="REVIEW_REQUIRED" if changed else "PASS",
        input_sha256=digest(raw),
        model="fictional-fault-model",
        baseline_revision=1,
        candidate_revision=2,
        baseline_sha256=baseline_pin,
        candidate_sha256=candidate_pin,
        added_ports=dict(inputs=["diagnostics"], outputs=[]),
        issues=issues,
        artifact_bytes_verified=False,
        runtime_compatibility_verified=False,
        deployment_authorized=False,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="model-interface-revision-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        stage_runtime(source, runtime)
        inputs.mkdir()
        for case in CASES:
            fixture = FIXTURES / f"{case}.json"
            (inputs / fixture.name).write_bytes(fixture.read_bytes())
        scratch_before = fingerprint(scratch)

        for case in CASES:
            fixture = inputs / f"{case}.json"
            raw = fixture.read_bytes()
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "revisions.py", "--input", str(fixture)],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == scratch_before,
                    f"{case}: replay files changed.")
            expected = expected_report(case, raw)
            exit_code = {"PASS": 0, "REVIEW_REQUIRED": 1, "ERROR": 2}[expected["status"]]
            require(run.returncode == exit_code and not run.stderr, f"{case}: unexpected exit or stderr.")
            report = json.loads(run.stdout)
            require(canonical_json(report) == canonical_json(expected),
                    f"{case}: checker output differed from the seeded contract.")
            results[case] = {"exit_code": exit_code, "report": report}

    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(result="PASS", cases=results, fixtures_unchanged=True,
                runtime_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-dir", type=Path, required=True,
                        help="Directory containing the pinned public checker files")
    args = parser.parse_args()
    print(json.dumps(replay(args.checker_dir), indent=2))


if __name__ == "__main__":
    main()
