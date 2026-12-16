"""Plan a transfer between two disposable fictional trees using exact manifests."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import runpy
import stat
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent


def require(condition, explanation):
    if not condition:
        raise RuntimeError(explanation)


def materialize(root, files, mtime):
    root.mkdir()
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        os.utime(path, (mtime, mtime))


def snapshot(root, paths, scan_export):
    manifest, _ = scan_export(root, set(paths))
    entries = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        name = path.relative_to(root).as_posix()
        entries[name] = (info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns,
                         info.st_dev, info.st_ino, info.st_nlink)
    return manifest, entries


def plan_transfer(source, destination, destination_entries):
    targets = {entry["path"]: entry for entry in destination["files"]}
    decisions = {}
    for entry in source["files"]:
        path = entry["path"]
        target = targets.get(path)
        if target is not None:
            identical = (entry["bytes"], entry["sha256"]) == (target["bytes"], target["sha256"])
            decision = ("skip", "same_bytes") if identical else ("conflict", "different_bytes")
        elif path in destination_entries or any(
                parent.as_posix() in targets for parent in PurePosixPath(path).parents):
            decision = ("conflict", "destination_path_occupied")
        else:
            decision = ("copy", "destination_missing")
        action, reason = decision
        decisions[path] = {"decision": action, "reason": reason}
    return decisions


def replay(root, seed, release):
    cases = seed["cases"]
    expected = {case["path"]: case["expected"] for case in cases}
    require(len(cases) == len(expected) == 3
            and {item["decision"] for item in expected.values()} == {"copy", "skip", "conflict"},
            "Expected one copy, one skip, and one conflict case.")
    source_files = {case["path"]: case["source"] for case in cases}
    destination_files = {case["path"]: case["destination"] for case in cases if case["destination"] is not None}
    require(not source_files.keys() & seed["destination_only"].keys(), "Destination-only paths must be distinct.")
    destination_files.update(seed["destination_only"])
    for name in source_files.keys() | destination_files.keys():
        release["valid_path"](name)

    source_root, destination_root = root / "source", root / "destination"
    materialize(source_root, source_files, seed["source_mtime"])
    materialize(destination_root, destination_files, seed["destination_mtime"])
    before_source = snapshot(source_root, source_files, release["scan_export"])
    before_destination = snapshot(destination_root, destination_files, release["scan_export"])
    source, source_entries = before_source
    destination, destination_entries = before_destination
    sources = {entry["path"]: entry for entry in source["files"]}
    targets = {entry["path"]: entry for entry in destination["files"]}
    skip = next(path for path, item in expected.items() if item["decision"] == "skip")
    conflict = next(path for path, item in expected.items() if item["decision"] == "conflict")
    require(source_entries[skip][2] != destination_entries[skip][2],
            "The skip case needs different modification times.")
    require(sources[conflict]["bytes"] == targets[conflict]["bytes"],
            "The conflict case needs equal file sizes.")

    actual = plan_transfer(source, destination, destination_entries)
    require(actual == expected, "The transfer decisions differ from the seed.")
    require(not actual.keys() & seed["destination_only"].keys(), "A destination-only path entered the plan.")
    require(snapshot(source_root, source_files, release["scan_export"]) == before_source,
            "The source tree changed during planning.")
    require(snapshot(destination_root, destination_files, release["scan_export"]) == before_destination,
            "The destination tree changed during planning.")
    return actual


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    release = runpy.run_path(str(HERE.parent / "release-manifest" / "create_manifest.py"))
    try:
        seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="transfer-manifest-") as directory:
            cases = replay(Path(directory), seed, release)
        require(not Path(directory).exists(), "Temporary replay state remained on disk.")
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, release["CreateError"]):
        raise SystemExit("Could not replay the fictional transfer manifests.") from None
    print(json.dumps({"result": "PASS", "cases": cases, "source_unchanged": True,
                      "destination_unchanged": True, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
