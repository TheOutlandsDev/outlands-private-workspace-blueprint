#!/usr/bin/env python3
"""Verify the pinned Retrieval Evaluation Calculator with fictional rankings."""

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
    "retrieval.py": (2429, "2c01771212867b8e273580a8374cc573fd1867f4e63082fedfdee550d825d17f"),
    "knowledge_core.py": (3885, "288888d198b77c050404dc817d2f7878fe9038c48f2b433ea56c43a738a914cf"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2065, "7d146202f2b3f795c82e21788c5ff03146b635a8a4cd390f9b5748f552030238"),
}
CASE_NAMES = {"short_ranking", "empty_ranking", "stale_reference_below_cutoff"}
AGGREGATE_FIELDS = {
    "macro_precision_at_k": "precision_at_k",
    "macro_recall_at_k": "recall_at_k",
    "mean_reciprocal_rank_at_k": "reciprocal_rank_at_k",
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(data):
    return sha256(data).hexdigest()


def load_calculator(source, scratch):
    files = {}
    for name, (size, pin) in MEMBERS.items():
        with (source / name).open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and digest(data) == pin,
                f"Pinned public calculator file did not match: {name}")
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


def request_for(seed, case, documents):
    queries = []
    for name in case["query_ids"]:
        query = seed["queries"][name]
        ranked = [reference(documents[document_id]) for document_id in query["ranked"]]
        overrides = query.get("ranked_revision_overrides", {})
        for ref in ranked:
            ref["revision"] = overrides.get(ref["id"], ref["revision"])
        queries.append({"id": name, "ranked": ranked,
                        "relevant": [reference(documents[document_id]) for document_id in query["relevant"]]})
    return {"format": "outlands-retrieval-evaluation-v1", "k": seed["k"],
            "documents": list(documents.values()), "queries": queries}


def accounted(count):
    return {"input_rows": count, "accepted_records": count, "duplicate_rows": 0,
            "conflict_rows": 0, "rejected_rows": 0}


def ratio(value):
    numerator, denominator = value.split("/")
    return {"numerator": numerator, "denominator": denominator}


def verify_case(name, case, run, request, input_raw):
    require(run.returncode == case["exit_code"] and not run.stderr, f"{name}: unexpected exit or stderr.")
    report = json.loads(run.stdout)
    metrics, per_query = None, None
    if case["status"] == "PASS":
        query, = request["queries"]
        scores = {key: ratio(value) for key, value in case["scores"].items()}
        per_query = [{"id": query["id"], **case["ranking_counts"], **scores}]
        metrics = {aggregate: scores[key] for aggregate, key in AGGREGATE_FIELDS.items()}
    expected = {
        "format": "outlands-retrieval-metrics-v1", "status": case["status"],
        "input_sha256": digest(input_raw), "issues": case["issues"], "k": request["k"],
        "counts": {"documents": accounted(len(request["documents"])),
                   "queries": accounted(len(request["queries"]))},
        "metrics": metrics, "per_query": per_query,
        "relevance_authority_verified": False, "retrieval_performed": False, "model_quality_verified": False,
        "target_changes_performed": False, "source_authority_verified": False, "content_privacy_verified": False,
    }
    require(json.dumps(report, sort_keys=True) == json.dumps(expected, sort_keys=True),
            f"{name}: calculator report differed from the seeded contract.")
    return {"exit_code": run.returncode, "status": report["status"], "counts": report["counts"],
            "metrics": report["metrics"], "per_query": report["per_query"], "issues": report["issues"]}


def replay(scratch, runtime, seed):
    cases = seed["cases"]
    require(cases.keys() == CASE_NAMES, "The replay requires all three seeded cases.")
    documents = {row["id"]: row for row in seed["documents"]}
    inputs = scratch / "inputs"
    inputs.mkdir()
    requests = {name: request_for(seed, case, documents) for name, case in cases.items()}
    for name, request in requests.items():
        (inputs / f"{name}.json").write_text(
            json.dumps(request, ensure_ascii=False) + "\n", encoding="utf-8",
        )
    original_inputs, original_runtime = fingerprint(inputs), fingerprint(runtime)
    results = {}
    for name, case in cases.items():
        path = inputs / f"{name}.json"
        input_raw = path.read_bytes()
        run = subprocess.run(
            [sys.executable, "-E", "-s", "-B", "retrieval.py", "--input", str(path)],
            cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
        )
        require(fingerprint(inputs) == original_inputs and fingerprint(runtime) == original_runtime,
                f"{name}: calculator modified the fictional inputs or its runtime.")
        results[name] = verify_case(name, case, run, requests[name], input_raw)
    require({path.name for path in scratch.iterdir()} == {"inputs", "runtime"},
            "Unexpected artifact outside the replay inputs or runtime.")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calculator-dir", required=True, type=Path)
    args = parser.parse_args()
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="retrieval-evaluation-replay-") as name:
        scratch = Path(name).resolve()
        runtime = load_calculator(args.calculator_dir, scratch)
        results = replay(scratch, runtime, seed)
    require(not scratch.exists(), "Retrieval evaluation replay scratch was not removed.")
    print(json.dumps({"result": "PASS", "cases": results, "inputs_unchanged": True,
                      "runtime_unchanged": True, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
