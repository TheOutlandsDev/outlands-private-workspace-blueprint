#!/usr/bin/env python3
"""Verify the pinned public Document Chunk Planner with fictional local inputs."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
MEMBERS = {
    "chunks.py": (2138, "d79ea78c297079f494fea997c26cbe769dbe5a0e29e8b1c9c726573e16393014"),
    "knowledge_core.py": (3885, "288888d198b77c050404dc817d2f7878fe9038c48f2b433ea56c43a738a914cf"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2065, "7d146202f2b3f795c82e21788c5ff03146b635a8a4cd390f9b5748f552030238"),
}
CASE_NAMES = {"exact_overlap", "unicode_offsets", "changed_source"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(data):
    return sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def load_planner(source, scratch):
    files = {}
    for name, (size, pin) in MEMBERS.items():
        with (source / name).open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and digest(data) == pin,
                f"Pinned public planner file did not match: {name}")
        files[name] = data
    runtime = scratch / "runtime"
    runtime.mkdir()
    for name, data in files.items():
        (runtime / name).write_bytes(data)
    return runtime


def fingerprint(root):
    entries = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        is_file = stat.S_ISREG(info.st_mode)
        require(is_file or stat.S_ISDIR(info.st_mode), "Unexpected replay entry type.")
        checksum = digest(path.read_bytes()) if is_file else None
        entries[path.relative_to(root).as_posix()] = (
            info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, checksum,
        )
    return entries


def expected_chunks(case):
    windows = case["expected_windows"]
    if windows is None:
        return None
    document, = case["documents"]
    chunks = []
    for index, (start, end, byte_count) in enumerate(windows, 1):
        text = document["text"][start:end].encode("utf-8")
        require(len(text) == byte_count, "Seeded window has the wrong UTF-8 length.")
        chunks.append({
            "id": document["id"], "revision": document["revision"],
            "source_sha256": document["sha256"], "index": index, "start": start,
            "end": end, "characters": end - start, "utf8_bytes": byte_count, "sha256": digest(text),
        })
    return chunks


def verify_case(name, case, run, input_raw):
    require(run.returncode == case["exit_code"] and not run.stderr, f"{name}: unexpected exit or stderr.")
    report = json.loads(run.stdout)
    chunks = expected_chunks(case)
    rejected = len(case["issues"])
    total = len(case["documents"])
    expected = {
        "format": "outlands-document-chunk-plan-v1", "status": case["status"],
        "input_sha256": digest(input_raw), "policy": case["policy"],
        "policy_sha256": digest(encoded(case["policy"])), "issues": case["issues"],
        "counts": {"documents": {"input_rows": total, "accepted_records": total - rejected,
                                 "duplicate_rows": 0, "conflict_rows": 0, "rejected_rows": rejected}},
        "chunks": chunks, "chunk_count": len(chunks) if chunks is not None else None,
        "offset_unit": "UNICODE_CODE_POINT", "end_boundary": "EXCLUSIVE",
        "text_emitted": False, "token_budget_verified": False, "target_updates_plan_only": True,
        "source_authority_verified": False, "content_privacy_verified": False,
        "target_changes_performed": False,
    }
    require(encoded(report) == encoded(expected), f"{name}: report differed from the seeded contract.")
    return {
        "exit_code": run.returncode, "status": report["status"], "counts": report["counts"]["documents"],
        "windows": case["expected_windows"], "chunk_count": report["chunk_count"], "issues": report["issues"],
    }


def replay(scratch, runtime, cases):
    require(cases.keys() == CASE_NAMES, "The replay requires all three seeded cases.")
    inputs = scratch / "inputs"
    inputs.mkdir()
    for name, case in cases.items():
        request = {"format": "outlands-document-chunks-v1", "documents": case["documents"],
                   "policy": case["policy"]}
        (inputs / f"{name}.json").write_text(
            json.dumps(request, ensure_ascii=False) + "\n", encoding="utf-8",
        )
    original_inputs = fingerprint(inputs)
    original_runtime = fingerprint(runtime)
    results = {}
    for name, case in cases.items():
        path = inputs / f"{name}.json"
        input_raw = path.read_bytes()
        run = subprocess.run(
            [sys.executable, "-E", "-s", "-B", "chunks.py", "--input", str(path)],
            cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
        )
        require(fingerprint(inputs) == original_inputs and fingerprint(runtime) == original_runtime,
                f"{name}: planner modified the fictional inputs or its runtime.")
        results[name] = verify_case(name, case, run, input_raw)
    require({path.name for path in scratch.iterdir()} == {"inputs", "runtime"},
            "Unexpected artifact outside the replay inputs or runtime.")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--planner-dir", required=True, type=Path)
    args = parser.parse_args()
    cases = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="document-chunk-replay-") as name:
        scratch = Path(name).resolve()
        runtime = load_planner(args.planner_dir, scratch)
        results = replay(scratch, runtime, cases)
    require(not scratch.exists(), "Document chunk replay scratch was not removed.")
    print(json.dumps({"result": "PASS", "cases": results, "inputs_unchanged": True,
                      "runtime_unchanged": True, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
