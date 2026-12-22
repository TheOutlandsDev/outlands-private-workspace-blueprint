#!/usr/bin/env python3
"""Verify the pinned Candidate Evaluation Gate Planner on fictional predictions."""

import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
MEMBERS = {
    "gates.py": (5048, "0e4ea24fa09ee65dad9ebd9e7daffa6949ebd10567bb82729323d8816c067066"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2176, "1ab20fbde297528a6d8df377b0dc30f5fc399199093930732b5e9d391de8502a"),
}
CASE_NAMES = {"meets_gate", "misses_gate", "wrong_prompt_pin"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(data):
    return sha256(data).hexdigest()


def canonical_json(value):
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


def scope_pins(seed):
    labels = seed["labels"]
    taxonomy = {**labels, "labels": sorted(labels["labels"])}
    cohort = sorted(seed["cohort"], key=lambda row: row["id"])
    return {"taxonomy_sha256": digest(canonical_json(taxonomy)),
            "cohort_sha256": digest(canonical_json(cohort))}


def model(seed, revision, prompt_pin, policy_pin, predictions, scope):
    return {
        "id": seed["model_id"], "revision": revision, **scope,
        "prompt_sha256": prompt_pin, "decision_policy_sha256": policy_pin,
        "predictions": [{"id": name, "label": label} for name, label in predictions.items()],
    }


def request_for(seed, case, scope):
    prompt_pins = {name: digest(text.encode("utf-8")) for name, text in seed["prompt_declarations"].items()}
    policy_pin = digest(seed["decision_policy_declaration"].encode("utf-8"))
    return {
        "format": "outlands-candidate-evaluation-gate-v1", "labels": seed["labels"], "cohort": seed["cohort"],
        "baseline": model(seed, 1, prompt_pins["baseline"], policy_pin, seed["baseline_predictions"], scope),
        "candidate": model(seed, 2, prompt_pins[case["candidate_prompt"]], policy_pin,
                           seed["candidate_predictions"][case["candidate_predictions"]], scope),
        "policy": {**seed["gate_policy"], "required_prompt_sha256": prompt_pins["candidate"],
                   "required_decision_policy_sha256": policy_pin},
    }


def accounted(count):
    return {"input_rows": count, "accepted_records": count, "duplicate_rows": 0,
            "conflict_rows": 0, "rejected_rows": 0}


def ratio(numerator, denominator):
    exact = Fraction(numerator, denominator)
    return {"numerator": numerator, "denominator": denominator,
            "exact_fraction": f"{exact.numerator}/{exact.denominator}"}


def metric_row(counts, cohort_size):
    return {"cohort": cohort_size, **counts, "accuracy": ratio(counts["correct"], cohort_size),
            "abstention": ratio(counts["abstained"], cohort_size)}


def verify_case(name, case, run, request, input_raw, scope, baseline_counts):
    require(run.returncode == case["exit_code"] and not run.stderr, f"{name}: unexpected exit or stderr.")
    report = json.loads(run.stdout)
    cohort_size = len(request["cohort"])
    metrics, assessment = None, None
    candidate_counts = case["expected_counts"]
    if candidate_counts is not None:
        metrics = {"baseline": metric_row(baseline_counts, cohort_size),
                   "candidate": metric_row(candidate_counts, cohort_size)}
        assessment = {
            "eligible_for_manual_review": not case["failed_criteria"],
            "failed_criteria": case["failed_criteria"],
            "accuracy_delta": ratio(candidate_counts["correct"] - baseline_counts["correct"], cohort_size),
            "abstention_delta": ratio(candidate_counts["abstained"] - baseline_counts["abstained"], cohort_size),
        }
    expected = {
        "format": "outlands-candidate-evaluation-review-v1", "status": case["status"],
        "input_sha256": digest(input_raw), "issues": case["issues"], **scope,
        "counts": {"cohort": accounted(cohort_size),
                   "baseline": accounted(len(request["baseline"]["predictions"])),
                   "candidate": accounted(len(request["candidate"]["predictions"]))},
        "metrics": metrics, "assessment": assessment,
        "declarations_independently_verified": False, "content_privacy_verified": False,
        "execution_authorized": False, "target_changes_performed": False, "artifact_bytes_verified": False,
        "label_truth_verified": False, "holdout_independence_verified": False,
        "deploy_authorized": False, "release_performed": False, "training_performed": False,
    }
    require(canonical_json(report) == canonical_json(expected),
            f"{name}: planner report differed from the seeded contract.")
    return {"exit_code": run.returncode, "status": report["status"], "issues": report["issues"],
            "metrics": report["metrics"], "assessment": report["assessment"],
            "deploy_authorized": report["deploy_authorized"]}


def replay(scratch, runtime, seed):
    cases = seed["cases"]
    require(cases.keys() == CASE_NAMES, "The replay requires all three seeded cases.")
    inputs = scratch / "inputs"
    inputs.mkdir()
    scope = scope_pins(seed)
    requests = {name: request_for(seed, case, scope) for name, case in cases.items()}
    for name, request in requests.items():
        (inputs / f"{name}.json").write_bytes(canonical_json(request))
    original_inputs, original_runtime = fingerprint(inputs), fingerprint(runtime)
    results = {}
    for name, case in cases.items():
        path = inputs / f"{name}.json"
        input_raw = path.read_bytes()
        run = subprocess.run(
            [sys.executable, "-E", "-s", "-B", "gates.py", "--input", str(path)],
            cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
        )
        require(fingerprint(inputs) == original_inputs and fingerprint(runtime) == original_runtime,
                f"{name}: planner modified the fictional inputs or its runtime.")
        results[name] = verify_case(name, case, run, requests[name], input_raw,
                                    scope, seed["baseline_expected_counts"])
    require({path.name for path in scratch.iterdir()} == {"inputs", "runtime"},
            "Unexpected artifact outside the replay inputs or runtime.")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--planner-dir", required=True, type=Path)
    args = parser.parse_args()
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="candidate-evaluation-gate-replay-") as name:
        scratch = Path(name).resolve()
        runtime = load_planner(args.planner_dir, scratch)
        results = replay(scratch, runtime, seed)
    require(not scratch.exists(), "Candidate evaluation replay scratch was not removed.")
    print(json.dumps({"result": "PASS", "cases": results, "inputs_unchanged": True,
                      "runtime_unchanged": True, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
