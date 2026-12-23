#!/usr/bin/env python3
"""Screen three fictional exports with the pinned public auditor offline."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parent / "fixtures"
PINNED_FILES = {
    "release_audit.py": (17016, "f36a65dee30f9bd50b12bd30b5a2d6323956a6977e92b483f6ce5eb4dd527b52"),
    "audit_windows.py": (14812, "6a2a9bdb6bc4087a9f2486cf91d5cf2492e0a3d6b59b3aec218cec1aec4cff3c"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "THIRD-PARTY-NOTICES.md": (1133, "1c69dbb86a1f028621a0423f0db69adf9d7318da0fd20c627b7ffb8f841c8a4e"),
}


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


def stage_runtime(checker, runtime):
    runtime.mkdir()
    for name, (size, expected_digest) in PINNED_FILES.items():
        path = checker / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular public file: {name}")
        with path.open("rb") as handle:
            raw = handle.read(size + 1)
        require(len(raw) == size and digest(raw) == expected_digest,
                f"Pinned public audit file did not match: {name}")
        (runtime / name).write_bytes(raw)


def stage_files(folder, files):
    folder.mkdir()
    for name, raw in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


def expected_report(files, findings=(), errors=()):
    return dict(
        schema_version=1, status="REVIEW_REQUIRED" if findings or errors else "NO_PATTERN_FINDINGS",
        inventory=[dict(path=name, size=len(raw), sha256=digest(raw)) for name, raw in sorted(files.items())],
        findings=list(findings), errors=list(errors), excluded=[],
        scope=dict(max_entries=20_000, max_file_bytes=2 * 1024 * 1024, max_total_bytes=64 * 1024 * 1024,
                   bytes_read=sum(map(len, files.values())), git_history_scanned=False, semantic_ip_review=False),
    )


def summary(report):
    counts = dict(Counter(finding["rule"] for finding in report["findings"]))
    return dict(status=report["status"], files=len(report["inventory"]), findings=counts, errors=report["errors"])


def check_cli(runtime, protected, root, options, expected_exit, expected_summary, output, expected_output):
    before = [fingerprint(path) for path in protected]
    output_before = fingerprint(output.parent)
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(runtime / "release_audit.py"), "--root", str(root), *options],
        cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
    )
    require([fingerprint(path) for path in protected] == before, f"{root.name}: staged inputs changed.")
    require(result.returncode == expected_exit and not result.stderr, f"{root.name}: unexpected exit or stderr.")
    observed = json.loads(result.stdout)
    require(observed == expected_summary, f"{root.name}: unexpected audit summary.")
    output_after = fingerprint(output.parent)
    value = None
    if expected_output is not None:
        entry = output_after.pop(output.name, None)
        require(entry is not None and stat.S_ISREG(entry[2]), f"{root.name}: expected a new audit output.")
        value = json.loads(output.read_bytes())
        require(value == expected_output, f"{root.name}: unexpected audit output.")
        output_before.pop(".")
        output_after.pop(".")
    require(output_after == output_before, f"{root.name}: unexpected output changes.")
    return dict(exit_code=expected_exit, summary=observed, output=value)


def replay(checker):
    fixture_state = fingerprint(FIXTURES)
    require(fixture_state.keys() == {".", "exports.json", "deny.json"}, "Unexpected fixture files.")
    seed = json.loads((FIXTURES / "exports.json").read_bytes())
    deny_raw = (FIXTURES / "deny.json").read_bytes()
    marker, = json.loads(deny_raw)
    clean = {name: text.encode("ascii") for name, text in seed["clean"].items()}
    require(clean.keys() == {"docs/overview.txt", "examples/reading.txt"}, "Unexpected fictional export files.")
    marked, drifted = dict(clean), dict(clean)
    marked["docs/overview.txt"] += seed["marked_line"].encode("ascii")
    drifted["examples/reading.txt"] = seed["drifted_reading"].encode("ascii")
    original, changed = clean["examples/reading.txt"], drifted["examples/reading.txt"]
    require(len(original) == len(changed) and sum(a != b for a, b in zip(original, changed)) == 1,
            "The drifted export must differ by one byte.")

    clean_report = expected_report(clean)
    marked_report = expected_report(marked, findings=[dict(path="docs/overview.txt", rule="PRIVATE_LITERAL", line=2)])
    drift_report = expected_report(drifted, errors=["MANIFEST_MISMATCH"])

    with TemporaryDirectory(prefix="public-release-audit-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime, controls, outputs = (scratch / name for name in ("runtime", "controls", "outputs"))
        clean_dir, marked_dir, drift_dir = (scratch / name for name in ("clean", "marked", "drifted"))
        stage_runtime(checker, runtime)
        stage_files(controls, {"deny.json": deny_raw})
        stage_files(clean_dir, clean)
        stage_files(marked_dir, marked)
        stage_files(drift_dir, drifted)
        outputs.mkdir()
        protected = (FIXTURES, runtime, controls, clean_dir, marked_dir, drift_dir)
        deny_args = ["--deny-file", str(controls / "deny.json")]

        manifest = outputs / "reviewed-manifest.json"
        created = check_cli(
            runtime, protected, clean_dir, [*deny_args, "--write-manifest", str(manifest)],
            0, summary(clean_report), manifest, dict(schema_version=1, inventory=clean_report["inventory"]),
        )
        manifest_args = ["--manifest", str(manifest)]
        clean_output = outputs / "clean-report.json"
        clean_match = check_cli(
            runtime, protected, clean_dir, [*deny_args, *manifest_args, "--report", str(clean_output)],
            0, summary(clean_report), clean_output, clean_report,
        )

        marked_output = outputs / "marked-report.json"
        finding = check_cli(
            runtime, protected, marked_dir, [*deny_args, "--report", str(marked_output)],
            1, summary(marked_report), marked_output, marked_report,
        )
        require(marker.casefold() not in marked_output.read_text(encoding="utf-8").casefold(),
                "The report echoed the fictional marker.")
        denied = outputs / "denied-manifest.json"
        manifest_refusal = check_cli(
            runtime, protected, marked_dir, [*deny_args, "--write-manifest", str(denied)],
            2, dict(status="ERROR", code="AUDIT_INPUT_OR_OUTPUT_ERROR"), denied, None,
        )

        drift_output = outputs / "drift-report.json"
        drift = check_cli(
            runtime, protected, drift_dir, [*deny_args, *manifest_args, "--report", str(drift_output)],
            1, summary(drift_report), drift_output, drift_report,
        )

    require(fingerprint(FIXTURES) == fixture_state, "The replay changed its fixtures.")
    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(result="PASS", cases={
        "clean-export": dict(manifest=created, comparison=clean_match),
        "fictional-private-marker": dict(scan=finding, manifest_refusal=manifest_refusal),
        "changed-export": drift,
    }, staged_inputs_unchanged=True, fixtures_unchanged=True, marker_text_omitted=True,
        marked_manifest_not_written=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-dir", type=Path, required=True,
                        help="Directory containing the pinned public Release Audit files")
    args = parser.parse_args()
    print(json.dumps(replay(args.checker_dir), indent=2))


if __name__ == "__main__":
    main()
