#!/usr/bin/env python3
"""Back up and restore fictional stopped-state bytes offline."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
RELEASE_FIXTURES = HERE.parent / "release-preflight-replay" / "fixtures"
PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "THIRD-PARTY-NOTICES.md": (705, "5992803acc9e50c5f703cd774a023629efc8808d8675ecf6f8937635cd321228"),
    "transfer.py": (26090, "51082b5a81a8c0a762ba0cfa94d9b4e2bd005de37db599a5e9056f22cc8d7740"),
    "transfer_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
}
MANIFEST_SHA256 = "c70f2d44f097dd3c46b2bcaf7c530b7489daff9b8ceb8dbcedba131df04cec50"
REFUSAL = {"status": "ERROR", "code": "TRANSFER_REFUSED_OR_FAILED", "partial_destination": "retained"}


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


def stage_runtime(checker, runtime):
    runtime.mkdir()
    for name, (size, expected_digest) in PINNED_FILES.items():
        path = checker / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular public file: {name}")
        with path.open("rb") as handle:
            raw = handle.read(size + 1)
        require(len(raw) == size and digest(raw) == expected_digest,
                f"Pinned public transfer file did not match: {name}")
        (runtime / name).write_bytes(raw)


def stage_files(folder, files):
    folder.mkdir()
    for name, raw in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


def tree_hashes(tree):
    return {name: info[-1] for name, info in fingerprint(tree).items()}


def verify_args(bundle):
    return ["verify", "--bundle", str(bundle), "--expected-manifest-sha", MANIFEST_SHA256]


def restore_args(bundle, destination):
    return ["restore", "--bundle", str(bundle), "--destination", str(destination),
            "--expected-manifest-sha", MANIFEST_SHA256, "--confirm-stopped"]


def check_cli(label, runtime, protected, args, expected, exit_code):
    before = [fingerprint(path) for path in protected]
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(runtime / "transfer.py"), *args],
        cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
    )
    require([fingerprint(path) for path in protected] == before, f"{label}: protected files changed.")
    require(result.returncode == exit_code and not result.stderr, f"{label}: unexpected exit or stderr.")
    report = json.loads(result.stdout)
    require(report == expected, f"{label}: unexpected transfer report.")
    return dict(exit_code=exit_code, report=report)


def success(operation, files, total_bytes):
    return dict(status="VERIFIED", operation=operation, format="opaque-data-handoff-v1",
                files=files, bytes=total_bytes, manifest_sha256=MANIFEST_SHA256)


def replay(checker):
    fixture_dirs = (FIXTURES, RELEASE_FIXTURES)
    before_fixtures = [fingerprint(path) for path in fixture_dirs]
    require(before_fixtures[0].keys() == {".", "controls.json", "expected-manifest.json"},
            "Unexpected Verified Transfers fixture files.")
    release = json.loads((RELEASE_FIXTURES / "files.json").read_bytes())
    source_files = {name: raw.encode("ascii") for name, raw in release["current"].items()}
    require(source_files.keys() == {"bin/duct-check.py", "docs/notes.txt", "logs/previous.txt"},
            "Unexpected fictional source files.")
    controls = json.loads((FIXTURES / "controls.json").read_bytes())
    require(controls["tampered_path"] == "logs/previous.txt" and controls["occupied_path"] == "keep.txt",
            "Unexpected scenario paths.")
    original = source_files["logs/previous.txt"]
    tampered = controls["tampered_bytes"].encode("ascii")
    require(len(original) == len(tampered) and sum(a != b for a, b in zip(original, tampered)) == 1,
            "The corrupted payload must differ by one byte.")

    manifest = (FIXTURES / "expected-manifest.json").read_bytes()
    require(digest(manifest) == MANIFEST_SHA256, "The reviewed fictional manifest pin did not match.")
    inventory = [dict(path=name, size=len(raw), sha256=digest(raw)) for name, raw in sorted(source_files.items())]
    require(json.loads(manifest) == dict(schema_version=1, format="opaque-data-handoff-v1", inventory=inventory),
            "The fictional source bytes did not match the declared manifest.")
    checksum = (MANIFEST_SHA256 + "  MANIFEST.json\n").encode("ascii")
    file_count = len(inventory)
    byte_count = sum(row["size"] for row in inventory)

    with TemporaryDirectory(prefix="verified-transfers-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime, source, bundle, restored = (scratch / name for name in ("runtime", "source", "bundle", "restored"))
        corrupt, refused, occupied = (scratch / name for name in ("corrupt", "refused", "occupied"))
        stage_runtime(checker, runtime)
        stage_files(source, source_files)
        stage_files(occupied, {controls["occupied_path"]: controls["occupied_bytes"].encode("ascii")})
        source_hashes = tree_hashes(source)
        original_paths = (runtime, source, occupied, *fixture_dirs)

        backup = check_cli(
            "backup", runtime, original_paths,
            ["backup", "--source", str(source), "--destination", str(bundle), "--confirm-stopped"],
            success("backup", file_count, byte_count), 0,
        )
        require({path.name for path in bundle.iterdir()} == {"MANIFEST.json", "MANIFEST.sha256", "payload"},
                "The backup contained unexpected files.")
        require((bundle / "MANIFEST.json").read_bytes() == manifest and
                (bundle / "MANIFEST.sha256").read_bytes() == checksum, "Backup manifest or checksum differed.")
        require(tree_hashes(bundle / "payload") == source_hashes, "Backup tree differed from the source.")
        inputs = (*original_paths, bundle)
        verified = check_cli("verify", runtime, inputs, verify_args(bundle), success("verify", file_count, byte_count), 0)
        restored_result = check_cli(
            "restore", runtime, inputs, restore_args(bundle, restored), success("restore", file_count, byte_count), 0,
        )
        require(tree_hashes(restored) == source_hashes, "Restored tree differed from the source.")
        for name, raw in source_files.items():
            require((restored / name).read_bytes() == raw, f"Restored bytes differed: {name}")

        shutil.copytree(bundle, corrupt)
        (corrupt / "payload" / controls["tampered_path"]).write_bytes(tampered)
        require((corrupt / "MANIFEST.json").read_bytes() == manifest and
                (corrupt / "MANIFEST.sha256").read_bytes() == checksum,
                "The corruption control changed the pinned manifest or checksum.")
        protected = (*inputs, restored, corrupt)
        corrupt_verify = check_cli("corrupt verify", runtime, protected, verify_args(corrupt), REFUSAL, 2)
        corrupt_restore = check_cli("corrupt restore", runtime, protected, restore_args(corrupt, refused), REFUSAL, 2)
        require(not refused.exists(), "Restore created a destination for the corrupt bundle.")
        occupied_restore = check_cli(
            "occupied restore", runtime, protected, restore_args(bundle, occupied), REFUSAL, 2,
        )
        require(tree_hashes(source) == source_hashes, "The fictional backup source hashes changed.")

    require([fingerprint(path) for path in fixture_dirs] == before_fixtures, "The replay changed its fixtures.")
    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(
        result="PASS", cases={"verified-round-trip": dict(backup=backup, verify=verified, restore=restored_result),
                              "corrupted-bundle": dict(verify=corrupt_verify, restore=corrupt_restore),
                              "occupied-destination": occupied_restore},
        source_file_hashes={name: digest(raw) for name, raw in sorted(source_files.items())},
        source_unchanged=True, fixtures_unchanged=True, valid_bundle_unchanged=True,
        restored_bytes_match=True, corrupt_restore_destination_absent=True,
        occupied_destination_unchanged=True, scratch_removed=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-dir", type=Path, required=True,
                        help="Directory containing the pinned public Verified Transfers files")
    args = parser.parse_args()
    print(json.dumps(replay(args.checker_dir), indent=2))


if __name__ == "__main__":
    main()
