#!/usr/bin/env python3
"""Verify the published Document Intake Checker against fictional DOCX tables."""

import argparse
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
RELEASE = "document-intake-checker-0.1.0"
RELEASE_SIZE = 274373
RELEASE_SHA256 = "3641c5e101a38c12dfcf6d7fe041b56cefbe6ae093aaf1a314f03bf685b7f2a0"
MEMBERS = (
    "document_intake.py", "docx_core.py", "fictional_docx.py", "intake.py",
    "native_windows.py", "toolkit.py", "LICENSE", "THIRD-PARTY-NOTICES.txt",
)
CASE_NAMES = {"identical_duplicate", "conflicts_and_invalid_value", "mixed_validity"}
GENERATE_DOCX = """
import json
import sys
from fictional_docx import document

sys.stdout.buffer.write(document([
    {"kind": "paragraph", "text": "Fictional Cedar intake example."},
    {"kind": "table", "rows": json.load(sys.stdin)},
]))
"""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def load_checker(archive, scratch):
    with archive.open("rb") as handle:
        data = handle.read(RELEASE_SIZE + 1)
    require(len(data) == RELEASE_SIZE and sha256(data).hexdigest() == RELEASE_SHA256,
            "Document Intake Checker archive does not match the pinned release.")
    runtime = scratch / "runtime"
    runtime.mkdir()
    with ZipFile(BytesIO(data)) as package:
        for member in MEMBERS:
            (runtime / member).write_bytes(package.read(f"{RELEASE}/{member}"))
    return runtime


def python_run(runtime, *args, stdin=None):
    return subprocess.run(
        [sys.executable, "-E", "-s", "-B", *args],
        cwd=runtime, input=stdin, capture_output=True, timeout=20,
    )


def fingerprint(root):
    entries = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        is_file = stat.S_ISREG(info.st_mode)
        require(is_file or stat.S_ISDIR(info.st_mode), "Unexpected replay entry type.")
        digest = sha256(path.read_bytes()).hexdigest() if is_file else None
        entries[path.relative_to(root).as_posix()] = (
            info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, digest,
        )
    return entries


def verify_case(name, run, case, path, mapping_raw, rows):
    require(run.returncode == case["exit_code"] and not run.stderr,
            f"{name}: unexpected checker exit or stderr.")
    report = json.loads(run.stdout)
    preview = case["expected"]
    observed = {key: report[key] for key in preview}
    require(json.dumps(observed, sort_keys=True) == json.dumps(preview, sort_keys=True),
            f"{name}: unexpected records, diagnostics, row counts or review state.")

    csv_text = StringIO(newline="")
    csv.writer(csv_text, lineterminator="\n").writerows(rows)
    expected_evidence = {
        "format": "outlands-document-intake-v1",
        "source_format": "docx-table",
        "selected_table": "table-1",
        "table_position": 2,
        "source_row_basis": "ONE_BASED_SELECTED_TABLE_ROW",
        "source_sha256": sha256(path.read_bytes()).hexdigest(),
        "mapping_sha256": sha256(mapping_raw).hexdigest(),
        "normalized_table_sha256": sha256(csv_text.getvalue().encode()).hexdigest(),
    }
    require({key: report[key] for key in expected_evidence} == expected_evidence,
            f"{name}: source, mapping or selected-table evidence did not match.")
    require(report["imported"] is False and report["source_transformed"] is False
            and report["document_properties_exported"] is False,
            f"{name}: preview reported unexpected side effects.")
    return {"exit_code": run.returncode, "status": report["status"], "counts": report["counts"],
            "ready_for_explicit_review": report["ready_for_explicit_review"]}


def replay(scratch, runtime, seed):
    inputs = scratch / "inputs"
    inputs.mkdir()
    mapping = inputs / "mapping.json"
    mapping_raw = (json.dumps(seed["mapping"], indent=2) + "\n").encode()
    mapping.write_bytes(mapping_raw)
    cases = seed["cases"]
    require(cases.keys() == CASE_NAMES, "The replay requires all three seeded cases.")
    for name, case in cases.items():
        rows = [seed["header"], *case["rows"]]
        generated = python_run(runtime, "-c", GENERATE_DOCX, stdin=json.dumps(rows).encode())
        require(generated.returncode == 0 and not generated.stderr, f"{name}: DOCX generation failed.")
        (inputs / f"{name}.docx").write_bytes(generated.stdout)

    original_inputs = fingerprint(inputs)
    original_runtime = fingerprint(runtime)
    results = {}
    for name, case in cases.items():
        path = inputs / f"{name}.docx"
        run = python_run(runtime, "document_intake.py", "--input", str(path),
                         "--table", "table-1", "--mapping", str(mapping), stdin=b"")
        require(fingerprint(inputs) == original_inputs and fingerprint(runtime) == original_runtime,
                f"{name}: checker modified the fictional inputs or its runtime.")
        results[name] = verify_case(name, run, case, path, mapping_raw, [seed["header"], *case["rows"]])
    require({path.name for path in scratch.iterdir()} == {"inputs", "runtime"},
            "Unexpected artifact outside the replay inputs or runtime.")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-zip", required=True, type=Path)
    args = parser.parse_args()
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="document-intake-replay-") as name:
        scratch = Path(name).resolve()
        runtime = load_checker(args.checker_zip, scratch)
        results = replay(scratch, runtime, seed)
    require(not scratch.exists(), "Document intake replay scratch was not removed.")
    print(json.dumps({"result": "PASS", "cases": results, "inputs_unchanged": True,
                      "runtime_unchanged": True, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
