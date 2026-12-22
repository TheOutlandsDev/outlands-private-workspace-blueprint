#!/usr/bin/env python3
"""Run the released inventory and diff CLIs against disposable fictional trees."""

import argparse
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
PACKAGES = {
    "source-inventory-0.1.0": (
        262348, "0892468512f452bd45c75ba8c0ec7c14bb3fed038c9403b85d0d0bf6171b13ab",
        ("source_inventory.py", "inventory_windows.py", "classify_inventory.py", "LICENSE"),
    ),
    "source-inventory-diff-0.1.0": (
        203608, "96660698811dc4bee7b0c0ea1b6b0883f086d3a4b52e785b604404f5a059e386",
        ("inventory_diff.py", "LICENSE"),
    ),
}
ZERO_SKIPS = {"directories": 0, "files": 0, "links": 0, "nonregular": 0}
FIXTURE_MTIME = 1_893_456_000_000_000_000
FILE_BYTE_LIMIT = 128
REPORT_FILES = {"files.csv", "summary.json"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def load_tool(archive, scratch, name, entrypoint):
    size, digest, members = PACKAGES[name]
    with archive.open("rb") as handle:
        data = handle.read(size + 1)
    require(len(data) == size and sha256(data).hexdigest() == digest, f"Unexpected public release bytes for {name}.")
    destination = scratch / name
    destination.mkdir()
    with ZipFile(BytesIO(data)) as package:
        for member in members:
            (destination / member).write_bytes(package.read(f"{name}/{member}"))
    return destination / entrypoint


def cli(script, exit_code, *args):
    result = subprocess.run([sys.executable, "-I", "-B", str(script), *map(str, args)],
                            capture_output=True, text=True, encoding="utf-8", timeout=20)
    require(result.returncode == exit_code and not result.stderr,
            f"{script.name} did not exit with the expected code {exit_code}.")
    return json.loads(result.stdout)


def create_source(root, files):
    for name, record in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = record["text"].encode("utf-8")
        require(len(data) == record["bytes"] and sha256(data).hexdigest() == record["sha256"],
                "A fictional source file differs from its pinned metadata.")
        path.write_bytes(data)
        os.utime(path, ns=(FIXTURE_MTIME, FIXTURE_MTIME))


def report_bytes(run):
    require({path.name for path in run.iterdir()} == REPORT_FILES, "Unexpected inventory report files.")
    return {name: (run / name).read_bytes() for name in REPORT_FILES}


def capture(inventory, root, reports, label, expected, skipped, exclude=None):
    filters = ["--exclude-dir", exclude] if exclude is not None else []
    receipt = cli(inventory, 0, "--root", root, "--output-dir", reports, "--label", label,
                  "--max-files", 8, "--max-file-bytes", FILE_BYTE_LIMIT, "--max-total-bytes", 1024, *filters)
    require(receipt["result"] == "COMPLETE_WITH_EXCLUSIONS" and receipt["file_count"] == len(expected)
            and receipt["skipped"] == skipped, "The inventory CLI did not report the expected coverage.")
    name = receipt["snapshot"]
    require(Path(name).name == name and name not in {"", ".", ".."}, "Unexpected run directory name.")
    run = reports / name
    saved = report_bytes(run)
    summary = json.loads(saved["summary.json"])
    require(summary["coverage"] == "selected_regular_files_only" and summary["file_count"] == len(expected)
            and summary["hashed_file_count"] == len(expected) and summary["skipped"] == skipped
            and summary["total_bytes"] == sum(row["bytes"] for row in expected.values())
            and summary["files_csv_sha256"].lower() == sha256(saved["files.csv"]).hexdigest()
            and summary.get("additional_excluded_directories", []) == ([exclude] if exclude else []),
            "The saved inventory summary did not match the expected coverage and CSV.")
    rows = list(csv.DictReader(StringIO(saved["files.csv"].decode("utf-8"), newline="")))
    require([row["path"] for row in rows] == sorted(expected, key=lambda name: (name.casefold(), name)),
            "Inventory paths differed from the fictional selection.")
    for row in rows:
        wanted = expected[row["path"]]
        require(row["status"] == "ok" and row["path_escaped"] == "false"
                and int(row["bytes"]) == wanted["bytes"] and row["sha256"].lower() == wanted["sha256"],
                "A selected path's captured size or digest differed.")
    return run, saved


def replay(scratch, seed, inventory, diff):
    reports = scratch / "reports"
    reports.mkdir()
    root = scratch / "selected"
    files = seed["files"]
    create_source(root, files)
    before, original = capture(inventory, root, reports, "before", files, ZERO_SKIPS)

    scope = seed["scope"]
    scope_root = scratch / "scoped"
    create_source(scope_root, files)
    outside = scratch / scope["target_file"]
    outside_bytes = scope["target_text"].encode("utf-8") * 16
    require(len(outside_bytes) > FILE_BYTE_LIMIT, "The outside fixture must exceed the selected file byte limit.")
    outside.write_bytes(outside_bytes)
    excluded = scope_root / scope["excluded_dir"]
    excluded.mkdir()
    (excluded / scope["excluded_file"]).write_text(scope["excluded_text"], encoding="utf-8")
    link = scope_root / scope["link"]
    relative_target = "../" + outside.name
    link.symlink_to(relative_target)
    expected_skips = dict(ZERO_SKIPS, directories=1, links=1)
    _, scoped = capture(inventory, scope_root, reports, "scoped", files, expected_skips, exclude=excluded.name)
    require(scoped["files.csv"] == original["files.csv"] and link.is_symlink()
            and os.readlink(link) == relative_target and outside.read_bytes() == outside_bytes,
            "The scope case changed the selected rows or the fictional link target.")

    edit = seed["edit"]
    edited_path = root / edit["path"]
    before_edit = edited_path.stat()
    edited_path.write_bytes(edit["text"].encode("utf-8"))
    os.utime(edited_path, ns=(before_edit.st_atime_ns, before_edit.st_mtime_ns))
    after_edit = edited_path.stat()
    require((before_edit.st_size, before_edit.st_mtime_ns) == (after_edit.st_size, after_edit.st_mtime_ns),
            "The edit did not preserve size and modification time.")
    updated = {**files, edit["path"]: edit}
    after, edited_report = capture(inventory, root, reports, "after", updated, ZERO_SKIPS)
    diff_report = cli(diff, 1, "--before", before, "--after", after)
    require(diff_report["status"] == "DIFFERENCES_REPORTED" and not diff_report["issues"]
            and diff_report["counts"] == {"before": 3, "after": 3, "only_in_before": 0, "only_in_after": 0,
                                          "hash_or_size_changed": 1, "mtime_only_changed": 0, "unchanged": 2},
            "The public diff CLI did not report exactly one content-only change.")
    changed, = [row for row in diff_report["rows"] if row["classification"] != "UNCHANGED"]
    left, right = changed["before"], changed["after"]
    require(changed["path"] == edit["path"] and changed["classification"] == "HASH_OR_SIZE_CHANGED"
            and left["bytes"] == right["bytes"] == edit["bytes"] and left["modified_utc"] == right["modified_utc"]
            and left["sha256"].lower() == files[edit["path"]]["sha256"]
            and right["sha256"].lower() == edit["sha256"] != left["sha256"].lower(),
            "The saved reports did not identify the exact same-size edit.")
    for side, directory, saved in (("before", before, original), ("after", after, edited_report)):
        expected_hashes = {"files_csv_sha256": sha256(saved["files.csv"]).hexdigest(),
                           "summary_json_sha256": sha256(saved["summary.json"]).hexdigest()}
        require(report_bytes(directory) == saved and diff_report["input_hashes"][side] == expected_hashes,
                f"The {side} report changed or the diff did not read its exact bytes.")
    return {
        "exact_inventory": {"paths": sorted(files), "metadata_matched": True},
        "scope": {"selected_files": len(files), "excluded_directories": 1, "skipped_links": 1,
                  "selected_rows_unchanged": True},
        "same_size_edit": {"path": edit["path"], "bytes": edit["bytes"], "mtime_unchanged": True,
                           "classification": changed["classification"], "unchanged_files": 2,
                           "original_report_unchanged": True},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory-zip", type=Path, required=True)
    parser.add_argument("--diff-zip", type=Path, required=True)
    args = parser.parse_args()
    if not (3, 12) <= sys.version_info[:2] <= (3, 15):
        parser.error("Use Python 3.12 through 3.15 for these pinned tool releases.")
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="source-inventory-replay-", dir="/tmp") as directory:
        scratch = Path(directory)
        inventory = load_tool(args.inventory_zip, scratch, "source-inventory-0.1.0", "source_inventory.py")
        diff = load_tool(args.diff_zip, scratch, "source-inventory-diff-0.1.0", "inventory_diff.py")
        cases = replay(scratch, seed, inventory, diff)
    require(not scratch.exists(), "The disposable inventory directory was not removed.")
    print(json.dumps({"result": "PASS", "cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
