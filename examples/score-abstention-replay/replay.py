#!/usr/bin/env python3
"""Verify the pinned Score & Abstention Policy Checker on fictional scores."""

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
    "scores.py": (3003, "2377d93bdad6ae8b14228cc071f58daef3908ed66e11ca7b56f95d2e9197f90d"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2176, "1ab20fbde297528a6d8df377b0dc30f5fc399199093930732b5e9d391de8502a"),
}
CASE_NAMES = {"exact_thresholds", "tied_scores", "incorrect_winner"}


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


def verify_case(name, case, run, policy_sha256, input_raw):
    require(run.returncode == case["exit_code"] and not run.stderr, f"{name}: unexpected exit or stderr.")
    report = json.loads(run.stdout)
    decision = {"id": case["input"]["id"], "declared_label": case["input"]["declared_label"],
                **case["decision"]}
    expected = {
        "format": "outlands-score-abstention-review-v1", "status": case["status"],
        "input_sha256": digest(input_raw), "policy_sha256": policy_sha256, "issues": case["issues"],
        "counts": {"cases": {"input_rows": 1, "accepted_records": 1, "duplicate_rows": 0,
                             "conflict_rows": 0, "rejected_rows": 0}},
        "decisions": [decision],
        "summary": {"cases": 1, "abstentions": int(decision["computed_label"] is None),
                    "declaration_mismatches": int(not decision["agrees_with_policy"])},
        "confidence_calibrated": False, "label_truth_verified": False, "inference_performed": False,
        "declarations_independently_verified": False, "content_privacy_verified": False,
        "execution_authorized": False, "target_changes_performed": False,
    }
    require(json.dumps(report, sort_keys=True) == json.dumps(expected, sort_keys=True),
            f"{name}: checker report differed from the seeded contract.")
    return {"exit_code": run.returncode, "status": report["status"], "policy_sha256": report["policy_sha256"],
            "decision": report["decisions"][0], "summary": report["summary"], "issues": report["issues"]}


def replay(scratch, runtime, seed):
    cases = seed["cases"]
    require(cases.keys() == CASE_NAMES, "The replay requires all three seeded cases.")
    inputs = scratch / "inputs"
    inputs.mkdir()
    for name, case in cases.items():
        request = {"format": "outlands-score-abstention-v1", "policy": seed["policy"],
                   "cases": [case["input"]]}
        (inputs / f"{name}.json").write_text(json.dumps(request) + "\n", encoding="utf-8")
    original_inputs, original_runtime = fingerprint(inputs), fingerprint(runtime)
    results = {}
    for name, case in cases.items():
        path = inputs / f"{name}.json"
        input_raw = path.read_bytes()
        run = subprocess.run(
            [sys.executable, "-E", "-s", "-B", "scores.py", "--input", str(path)],
            cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
        )
        require(fingerprint(inputs) == original_inputs and fingerprint(runtime) == original_runtime,
                f"{name}: checker modified the fictional inputs or its runtime.")
        results[name] = verify_case(name, case, run, seed["policy_sha256"], input_raw)
    require({path.name for path in scratch.iterdir()} == {"inputs", "runtime"},
            "Unexpected artifact outside the replay inputs or runtime.")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-dir", required=True, type=Path)
    args = parser.parse_args()
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="score-abstention-replay-") as name:
        scratch = Path(name).resolve()
        runtime = load_checker(args.checker_dir, scratch)
        results = replay(scratch, runtime, seed)
    require(not scratch.exists(), "Score and abstention replay scratch was not removed.")
    print(json.dumps({"result": "PASS", "cases": results, "inputs_unchanged": True,
                      "runtime_unchanged": True, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
