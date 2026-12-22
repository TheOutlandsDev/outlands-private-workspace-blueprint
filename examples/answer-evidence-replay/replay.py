#!/usr/bin/env python3
"""Verify the pinned public Answer Evidence Checker with fictional citations."""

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
    "evidence.py": (2734, "da3b986db214d3cafee1c2f9edfc87f4ceb0a8d261fbbe6ca85cafab03359fce"),
    "knowledge_core.py": (3885, "288888d198b77c050404dc817d2f7878fe9038c48f2b433ea56c43a738a914cf"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2065, "7d146202f2b3f795c82e21788c5ff03146b635a8a4cd390f9b5748f552030238"),
}
CASE_NAMES = {"exact_quote", "wrong_quote", "stale_revision"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(data):
    return sha256(data).hexdigest()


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


def request_for(seed, case):
    document = seed["document"]
    answers = []
    for answer in case["answer_ids"]:
        citation = seed["citations"][answer]
        answers.append({
            "id": answer,
            "text": seed["answer_text"],
            "citations": [{
                "source": {"id": document["id"], "revision": citation["revision"], "sha256": document["sha256"]},
                "start": citation["start"], "end": citation["end"], "quote": citation["quote"],
            }],
        })
    return {"format": "outlands-answer-evidence-v1", "documents": [document], "answers": answers}


def accounted(count):
    return {"input_rows": count, "accepted_records": count, "duplicate_rows": 0,
            "conflict_rows": 0, "rejected_rows": 0}


def exact_evidence(answer):
    citation, = answer["citations"]
    return [{
        "id": answer["id"], "answer_sha256": digest(answer["text"].encode("utf-8")),
        "answer_characters": len(answer["text"]),
        "checked_citations": [{
            "source": citation["source"], "start": citation["start"], "end": citation["end"],
            "quote_sha256": digest(citation["quote"].encode("utf-8")),
        }],
    }]


def verify_case(name, case, run, request, input_raw):
    require(run.returncode == case["exit_code"] and not run.stderr, f"{name}: unexpected exit or stderr.")
    report = json.loads(run.stdout)
    expected = {
        "format": "outlands-answer-evidence-review-v1", "status": case["status"],
        "input_sha256": digest(input_raw), "issues": case["issues"],
        "counts": {"documents": accounted(1), "answers": accounted(len(request["answers"]))},
        "evidence": exact_evidence(request["answers"][0]) if name == "exact_quote" else None,
        "offset_unit": "UNICODE_CODE_POINT", "end_boundary": "EXCLUSIVE",
        "source_authority_verified": False, "content_privacy_verified": False,
        "target_changes_performed": False, "claim_support_verified": False,
        "factual_truth_verified": False, "answer_generated": False,
    }
    require(json.dumps(report, sort_keys=True) == json.dumps(expected, sort_keys=True),
            f"{name}: checker report differed from the seeded contract.")
    return {"exit_code": run.returncode, "status": report["status"], "counts": report["counts"],
            "evidence": report["evidence"], "issues": report["issues"]}


def replay(scratch, runtime, seed):
    cases = seed["cases"]
    require(cases.keys() == CASE_NAMES, "The replay requires all three seeded cases.")
    inputs = scratch / "inputs"
    inputs.mkdir()
    requests = {name: request_for(seed, case) for name, case in cases.items()}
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
            [sys.executable, "-E", "-s", "-B", "evidence.py", "--input", str(path)],
            cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
        )
        require(fingerprint(inputs) == original_inputs and fingerprint(runtime) == original_runtime,
                f"{name}: checker modified the fictional inputs or its runtime.")
        results[name] = verify_case(name, case, run, requests[name], input_raw)
    require({path.name for path in scratch.iterdir()} == {"inputs", "runtime"},
            "Unexpected artifact outside the replay inputs or runtime.")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-dir", required=True, type=Path)
    args = parser.parse_args()
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="answer-evidence-replay-") as name:
        scratch = Path(name).resolve()
        runtime = load_checker(args.checker_dir, scratch)
        results = replay(scratch, runtime, seed)
    require(not scratch.exists(), "Answer evidence replay scratch was not removed.")
    print(json.dumps({"result": "PASS", "cases": results, "inputs_unchanged": True,
                      "runtime_unchanged": True, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
