#!/usr/bin/env python3
"""Build and check the manifest for a fictional run offline."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
SELECTION = HERE / "fixtures" / "selection.json"
PROVENANCE_FIXTURES = HERE.parent / "run-provenance-replay" / "fixtures"
PINNED_TOOLS = {
    "builder": {
        "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
        "ORIGINS.md": (1916, "01323b70844e7a03ca73b5dd811a969910e370d2cfb67c5a6ace06691c795f05"),
        "artifacts.py": (1793, "38c0aae8802e6f7499a0197cb4cec6731fe5adf9bd0cf64e9e916a61168d701f"),
        "native_windows.py": (19631, "db7d61707e7218ebf7601e92d441f4cda8cb84fde7d566edc4561aa2be57def7"),
        "run_core.py": (2727, "93113a3886e3c6d09f9194a39d3bc323a0280f513f7d1249edb755604a3a109a"),
        "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    },
    "provenance": {
        "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
        "ORIGINS.md": (2051, "eb7613f05fafc230d5196ed8ba0659b2effe0e6997319c54acad609d974d69f7"),
        "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
        "provenance.py": (4693, "5f8cecd90af4c3b36dfc3d957dea760bb61dc74260dab12ee7afe89dd4399872"),
        "run_core.py": (2727, "93113a3886e3c6d09f9194a39d3bc323a0280f513f7d1249edb755604a3a109a"),
        "snapshot.py": (5643, "1d61fea9309222c3faabcd8a3e8b85e1280290554f5e40c1ad676314f5038ee5"),
        "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    },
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


def stage_runtime(source, scratch):
    for tool, files in PINNED_TOOLS.items():
        runtime = scratch / tool
        runtime.mkdir()
        for name, (size, expected_digest) in files.items():
            path = source / tool / name
            require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular public file: {tool}/{name}")
            with path.open("rb") as handle:
                data = handle.read(size + 1)
            require(len(data) == size and digest(data) == expected_digest,
                    f"Pinned public checker file did not match: {tool}/{name}")
            (runtime / name).write_bytes(data)


def check_cli(scratch, label, tool, script, args, exit_code, expected):
    before = fingerprint(scratch)
    result = subprocess.run(
        [sys.executable, "-E", "-s", "-B", script, *args],
        cwd=scratch / tool, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
    )
    require(fingerprint(scratch) == before, f"{label}: checker changed the scratch files.")
    require(result.returncode == exit_code and not result.stderr, f"{label}: unexpected exit or stderr.")
    report = json.loads(result.stdout)
    require(canonical_json(report) == canonical_json(expected), f"{label}: unexpected checker report.")
    return dict(exit_code=exit_code, report=report)


def item_args(names, inputs):
    return [arg for name in names for arg in ("--item", name, str(inputs / f"{name}.txt"))]


def build_report(selection, manifest):
    return dict(
        status="PASS", format="outlands-run-artifact-build-v1",
        selection_sha256=digest(selection), manifest=manifest,
        manifest_sha256=digest(canonical_json(manifest)), source_paths_recorded=False,
        content_privacy_verified=False, target_changes_performed=False,
    )


def verify_provenance(scratch, inputs, bindings, seed, manifest):
    declarations = {"contract": seed["contract"], "manifest": manifest,
                    "snapshot": seed["snapshot"], "policy": seed["policy"]}
    args = []
    for name, declaration in declarations.items():
        path = inputs / f"{name}.json"
        path.write_bytes(canonical_json(declaration))
        args.extend((f"--{name}", str(path)))
    expected = dict(
        status="PASS", format="outlands-run-provenance-review-v1",
        run_id=seed["manifest"]["run_id"], contract_sha256=digest(canonical_json(seed["contract"])),
        manifest_sha256=seed["contract"]["manifest_sha256"],
        observed=[{key: row[key] for key in ("id", "bytes", "sha256")} for row in seed["manifest"]["artifacts"]],
        snapshot_status="PASS",
        steps=[dict(id=step["id"], code_version=step["code_version"]) for step in seed["contract"]["steps"]],
        issues=[], record_counts_independently_verified=False, execution_verified=False,
        source_authority_verified=False, target_changes_performed=False,
    )
    return check_cli(scratch, "provenance-handoff", "provenance", "provenance.py", args + bindings, 0, expected)


def replay(source):
    fixture_dirs = (SELECTION.parent, PROVENANCE_FIXTURES)
    fixture_state = [fingerprint(path) for path in fixture_dirs]
    selection_raw = SELECTION.read_bytes()
    selection = json.loads(selection_raw)
    reversed_raw = canonical_json(dict(selection, artifacts=list(reversed(selection["artifacts"]))))
    seed = json.loads((PROVENANCE_FIXTURES / "run.json").read_bytes())
    buffers = json.loads((PROVENANCE_FIXTURES / "artifacts.json").read_bytes())["artifacts"]
    artifacts = seed["manifest"]["artifacts"]
    names = [row["id"] for row in selection["artifacts"]]
    require(len(names) == 5 and set(names) == set(buffers) == {row["id"] for row in artifacts},
            "Unexpected fictional artifact cohort.")

    with TemporaryDirectory(prefix="run-artifact-manifest-replay-") as directory:
        scratch = Path(directory).resolve()
        inputs = scratch / "inputs"
        inputs.mkdir()
        stage_runtime(source, scratch)
        for name, data in buffers.items():
            (inputs / f"{name}.txt").write_bytes(data.encode("ascii"))
        selected = inputs / "selection.json"
        selected.write_bytes(selection_raw)
        reordered = inputs / "reordered.json"
        reordered.write_bytes(reversed_raw)
        bindings = item_args(names, inputs)
        complete = check_cli(
            scratch, "complete-selection", "builder", "artifacts.py", ["--selection", str(selected), *bindings],
            0, build_report(selection_raw, seed["manifest"]),
        )
        reverse = check_cli(
            scratch, "reordered-selection", "builder", "artifacts.py",
            ["--selection", str(reordered), *item_args(reversed(names), inputs)],
            0, build_report(reversed_raw, seed["manifest"]),
        )
        built = complete["report"]
        reversed_build = reverse["report"]
        require(canonical_json(built["manifest"]) == canonical_json(reversed_build["manifest"]) and
                built["manifest_sha256"] == reversed_build["manifest_sha256"],
                "Artifact ordering changed the canonical manifest.")
        missing = check_cli(
            scratch, "missing-artifact", "builder", "artifacts.py",
            ["--selection", str(selected), "--out", str(scratch / "unexpected-report.json"),
             *item_args((name for name in names if name != "result"), inputs)],
            2, dict(status="ERROR", code="BINDING_COVERAGE_INVALID"),
        )
        handoff = verify_provenance(scratch, inputs, bindings, seed, built["manifest"])

    require([fingerprint(path) for path in fixture_dirs] == fixture_state, "The replay changed its fixtures.")
    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(
        result="PASS", cases={"complete-selection": complete, "reordered-selection": reverse,
                              "missing-artifact": missing}, provenance_handoff=handoff,
        canonical_manifest_unchanged_under_reordering=True, fixtures_unchanged=True, scratch_removed=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-dir", type=Path, required=True,
                        help="Directory containing the pinned builder and provenance subdirectories")
    args = parser.parse_args()
    print(json.dumps(replay(args.checker_dir), indent=2))


if __name__ == "__main__":
    main()
