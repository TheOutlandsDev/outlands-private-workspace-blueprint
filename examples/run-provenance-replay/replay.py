#!/usr/bin/env python3
"""Replay three fictional runs through the pinned public provenance checker."""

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
    "provenance.py": (4693, "5f8cecd90af4c3b36dfc3d957dea760bb61dc74260dab12ee7afe89dd4399872"),
    "run_core.py": (2727, "93113a3886e3c6d09f9194a39d3bc323a0280f513f7d1249edb755604a3a109a"),
    "snapshot.py": (5643, "1d61fea9309222c3faabcd8a3e8b85e1280290554f5e40c1ad676314f5038ee5"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2051, "eb7613f05fafc230d5196ed8ba0659b2effe0e6997319c54acad609d974d69f7"),
}
CASES = {
    "valid-lineage": [],
    "changed-artifact": [{"code": "ARTIFACT_HASH_MISMATCH", "item": "result"}],
    "out-of-order-steps": [{"code": "ARTIFACT_NOT_AVAILABLE", "item": "summarize"}],
}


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


def stage_case(name, directory, seed, artifacts, changed_result):
    directory.mkdir()
    buffers = dict(artifacts)
    declaration = dict(seed)
    if name == "changed-artifact":
        buffers["result"] = changed_result
    if name == "out-of-order-steps":
        declaration["contract"] = dict(seed["contract"], steps=list(reversed(seed["contract"]["steps"])))

    args = []
    declaration_bytes = {}
    for role in ("contract", "manifest", "snapshot", "policy"):
        raw = canonical_json(declaration[role])
        declaration_bytes[role] = raw
        path = directory / f"{role}.json"
        path.write_bytes(raw)
        args.extend((f"--{role}", str(path)))

    observed = []
    for artifact, raw in sorted(buffers.items()):
        path = directory / f"{artifact}.txt"
        path.write_bytes(raw)
        args.extend(("--item", artifact, str(path)))
        observed.append(dict(id=artifact, bytes=len(raw), sha256=digest(raw)))

    issues = CASES[name]
    report = dict(
        format="outlands-run-provenance-review-v1",
        status="REVIEW_REQUIRED" if issues else "PASS",
        run_id="fictional-duct-run",
        contract_sha256=digest(declaration_bytes["contract"]),
        manifest_sha256=digest(declaration_bytes["manifest"]),
        observed=observed,
        snapshot_status="PASS",
        steps=[dict(id=step["id"], code_version=step["code_version"])
               for step in declaration["contract"]["steps"]],
        issues=issues,
        record_counts_independently_verified=False,
        execution_verified=False,
        source_authority_verified=False,
        target_changes_performed=False,
    )
    return args, report


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    require(fixtures_before.keys() == {".", "artifacts.json", "run.json"}, "Unexpected fixture files.")
    seed = json.loads((FIXTURES / "run.json").read_bytes())
    artifact_fixture = json.loads((FIXTURES / "artifacts.json").read_bytes())
    artifacts = {name: data.encode("ascii") for name, data in artifact_fixture["artifacts"].items()}
    require(artifacts.keys() == {"duct-readings", "normalizer", "normalized", "summarizer", "result"},
            "Unexpected fictional artifacts.")
    changed_result = artifact_fixture["changed_result"].encode("ascii")
    require(len(artifacts["result"]) == len(changed_result) and
            sum(left != right for left, right in zip(artifacts["result"], changed_result)) == 1,
            "The changed artifact must differ by one byte.")
    require([step["id"] for step in seed["contract"]["steps"]] == ["normalize", "summarize"],
            "The seeded producer must precede its consumer.")

    results = {}
    with TemporaryDirectory(prefix="run-provenance-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        stage_runtime(source, runtime)
        cases = {name: stage_case(name, scratch / name, seed, artifacts, changed_result) for name in CASES}
        scratch_before = fingerprint(scratch)

        for name, (args, expected) in cases.items():
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "provenance.py", *args],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == scratch_before,
                    f"{name}: replay files changed.")
            exit_code = 1 if CASES[name] else 0
            require(run.returncode == exit_code and not run.stderr, f"{name}: unexpected exit or stderr.")
            report = json.loads(run.stdout)
            require(canonical_json(report) == canonical_json(expected),
                    f"{name}: checker output differed from the seeded contract.")
            results[name] = dict(exit_code=exit_code, report=report)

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
