#!/usr/bin/env python3
"""Verify the pinned Context Manifest Checker with fictional dependencies."""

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
    "context_manifest.py": (2409, "f202a1599496867ca624f38957e8f58c6fc76507bfc90899fa2a331e666a6af3"),
    "knowledge_core.py": (3885, "288888d198b77c050404dc817d2f7878fe9038c48f2b433ea56c43a738a914cf"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2065, "7d146202f2b3f795c82e21788c5ff03146b635a8a4cd390f9b5748f552030238"),
}
CASE_NAMES = {"valid_chain", "stale_prerequisite", "dependency_cycle"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(data):
    return sha256(data).hexdigest()


def canonical_json(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def load_checker(source, scratch):
    files = {}
    for name, (size, pin) in MEMBERS.items():
        with (source / name).open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and digest(data) == pin,
                f"Pinned public checker file did not match: {name}")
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


def reference(document):
    return {key: document[key] for key in ("id", "revision", "sha256")}


def request_for(documents, case):
    relationships = []
    for entry in case["relationships"]:
        dependent = reference(documents[entry["dependent"]])
        prerequisite = reference(documents[entry["prerequisite"]])
        prerequisite["revision"] = entry.get("prerequisite_revision", prerequisite["revision"])
        relationships.append({"dependent": dependent, "prerequisite": prerequisite})
    return {"format": "outlands-context-manifest-v1", "documents": list(documents.values()),
            "relationships": relationships}


def accounted(count):
    return {"input_rows": count, "accepted_records": count, "duplicate_rows": 0,
            "conflict_rows": 0, "rejected_rows": 0}


def expected_manifest(request):
    documents = []
    for document in sorted(request["documents"], key=lambda entry: entry["id"]):
        text = document["text"]
        documents.append({**reference(document), "characters": len(text),
                          "utf8_bytes": len(text.encode("utf-8"))})
    relationships = sorted(request["relationships"],
                           key=lambda edge: (edge["dependent"]["id"], edge["prerequisite"]["id"]))
    return {"documents": documents, "relationships": relationships}


def verify_case(name, case, run, request, input_raw):
    require(run.returncode == case["exit_code"] and not run.stderr, f"{name}: unexpected exit or stderr.")
    report = json.loads(run.stdout)
    order = case["dependency_order"]
    manifest = expected_manifest(request) if order is not None else None
    expected = {
        "format": "outlands-context-manifest-review-v1", "status": case["status"],
        "input_sha256": digest(input_raw), "issues": case["issues"],
        "counts": {"documents": accounted(len(request["documents"])),
                   "relationships": accounted(len(request["relationships"]))},
        "manifest": manifest, "manifest_sha256": digest(canonical_json(manifest)) if manifest is not None else None,
        "dependency_order": order, "execution_performed": False, "target_changes_performed": False,
        "source_authority_verified": False, "content_privacy_verified": False,
    }
    require(canonical_json(report) == canonical_json(expected),
            f"{name}: checker report differed from the seeded contract.")
    return {"exit_code": run.returncode, "status": report["status"], "counts": report["counts"],
            "dependency_order": report["dependency_order"], "manifest_sha256": report["manifest_sha256"],
            "manifest_emitted": report["manifest"] is not None, "input_sha256": report["input_sha256"],
            "issues": report["issues"]}


def replay(scratch, runtime, seed):
    cases = seed["cases"]
    require(cases.keys() == CASE_NAMES, "The replay requires all three seeded cases.")
    documents = {row["id"]: row for row in seed["documents"]}
    inputs = scratch / "inputs"
    inputs.mkdir()
    requests = {name: request_for(documents, case) for name, case in cases.items()}
    checks = [(name, name, None) for name in cases]
    checks.append(("valid_chain_reformatted", "valid_chain", 2))
    for name, case_name, indent in checks:
        (inputs / f"{name}.json").write_text(
            json.dumps(requests[case_name], ensure_ascii=False, indent=indent) + "\n", encoding="utf-8",
        )
    original_inputs, original_runtime = fingerprint(inputs), fingerprint(runtime)
    results = {}
    for name, case_name, _ in checks:
        path = inputs / f"{name}.json"
        input_raw = path.read_bytes()
        run = subprocess.run(
            [sys.executable, "-E", "-s", "-B", "context_manifest.py", "--input", str(path)],
            cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
        )
        require(fingerprint(inputs) == original_inputs and fingerprint(runtime) == original_runtime,
                f"{name}: checker modified the fictional inputs or its runtime.")
        results[name] = verify_case(name, cases[case_name], run, requests[case_name], input_raw)
    reformatted = results.pop("valid_chain_reformatted")
    valid = results["valid_chain"]
    require(valid["input_sha256"] != reformatted["input_sha256"]
            and valid["manifest_sha256"] == reformatted["manifest_sha256"],
            "Reformatted input did not preserve the canonical manifest hash.")
    valid["formatting_control"] = {"input_hash_changed": True, "manifest_hash_unchanged": True}
    require({path.name for path in scratch.iterdir()} == {"inputs", "runtime"},
            "Unexpected artifact outside the replay inputs or runtime.")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-dir", required=True, type=Path)
    args = parser.parse_args()
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="context-manifest-replay-") as name:
        scratch = Path(name).resolve()
        runtime = load_checker(args.checker_dir, scratch)
        results = replay(scratch, runtime, seed)
    require(not scratch.exists(), "Context manifest replay scratch was not removed.")
    print(json.dumps({"result": "PASS", "cases": results, "inputs_unchanged": True,
                      "runtime_unchanged": True, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
