#!/usr/bin/env python3
"""Replay exact reports from the pinned public inference receipt reconciler."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parent / "fixtures"
PINNED_FILES = {
    "receipts.py": (5686, "e89244bb9911f264118b11cf244fccb35adf3bbe69e6b2833c69fdec0b6be5db"),
    "routing_core.py": (7828, "01a522a8df2b63202a158db989d8be3ae4876eb8c34e06c5969aa10749f71350"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2309, "20f4b2ef32d460d3289c3232b48ea4206551886f3fcefaad6b4d0fbd349b7869"),
}
CASES = ('fallback-succeeded', 'fallback-receipt-missing', 'result-output-mismatch')


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(data):
    return sha256(data).hexdigest()


def canonical_json(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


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


def stage_runtime(source, runtime):
    runtime.mkdir()
    for name, (size, expected_digest) in PINNED_FILES.items():
        path = source / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular public file: {name}")
        with path.open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and digest(data) == expected_digest,
                f"Pinned public checker file did not match: {name}")
        (runtime / name).write_bytes(data)


def accepted_count(rows):
    return dict(input_rows=rows, accepted_records=rows, duplicate_rows=0, conflict_rows=0, rejected_rows=0)


def expected_report(case, raw):
    fixture = json.loads(raw)
    missing = case == "fallback-receipt-missing"
    attempt_ids = ["attempt-primary"] if missing else ["attempt-primary", "attempt-reserve"]
    output_pin = None if missing else digest(b"invented HVAC replay: matched output")
    failures = {
        "fallback-succeeded": [],
        "fallback-receipt-missing": ["FALLBACK_RECEIPT_MISSING", "TERMINAL_OUTCOME_UNKNOWN"],
        "result-output-mismatch": ["RESULT_OUTPUT_PIN_MISMATCH"],
    }[case]
    pins = {
        "models_sha256": digest(canonical_json(fixture["models"])),
        "request_sha256": digest(canonical_json(fixture["request"])),
        "policy_sha256": digest(canonical_json(fixture["policy"])),
        "chain_sha256": digest(canonical_json(fixture["chain"])),
    }
    plan = dict(
        ordered_steps=[
            dict(step="primary-step", model="fictional-hvac-primary", eligible=True, failed_criteria=[],
                 next_step="reserve-step", on_failures=["timeout"]),
            dict(step="reserve-step", model="fictional-hvac-reserve", eligible=True, failed_criteria=[],
                 next_step=None, on_failures=[]),
        ],
        declared_steps=2, maximum_attempts=2, failed_criteria=[], eligible_for_manual_routing_review=True,
    )
    return dict(
        format="outlands-inference-receipts-report-v1",
        status="REVIEW_REQUIRED" if failures else "PASS",
        input_sha256=digest(raw),
        counts=dict(models=accepted_count(2), steps=accepted_count(2), attempts=accepted_count(len(attempt_ids))),
        issues=[dict(side="result", row=0, code=code) for code in failures],
        assessment=dict(attempts=len(attempt_ids), ordered_attempt_ids=attempt_ids,
                        observed_terminal_status="unknown" if missing else "succeeded",
                        final_attempt=attempt_ids[-1], output_sha256=output_pin, failed_criteria=failures,
                        eligible_for_manual_receipt_review=not failures),
        plan_assessment=plan, plan_sha256=digest(canonical_json(pins)),
        attempts_sha256=digest(canonical_json(fixture["attempts"])),
        declarations_independently_verified=False, content_privacy_verified=False,
        execution_authorized=False, target_changes_performed=False,
        capabilities_independently_verified=False, artifact_bytes_verified=False,
        input_units_measured=False, output_units_measured=False, inference_performed=False,
        inference_occurrence_verified=False, provider_contacted=False, output_content_verified=False,
        dispatch_authorized=False, **pins,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="inference-receipt-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        stage_runtime(source, runtime)
        inputs.mkdir()
        for case in CASES:
            fixture = FIXTURES / f"{case}.json"
            (inputs / fixture.name).write_bytes(fixture.read_bytes())
        scratch_before = fingerprint(scratch)

        for case in CASES:
            fixture = inputs / f"{case}.json"
            raw = fixture.read_bytes()
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "receipts.py", "--input", str(fixture)],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == scratch_before,
                    f"{case}: replay files changed.")
            expected = expected_report(case, raw)
            exit_code = 0 if case == "fallback-succeeded" else 1
            require(run.returncode == exit_code and not run.stderr, f"{case}: unexpected exit or stderr.")
            report = json.loads(run.stdout)
            require(canonical_json(report) == canonical_json(expected),
                    f"{case}: checker output differed from the seeded contract.")
            results[case] = {"exit_code": exit_code, "report": report}

    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(result="PASS", cases=results, fixtures_unchanged=True,
                runtime_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-dir", type=Path, required=True,
                        help="Directory containing the pinned public checker files")
    args = parser.parse_args()
    print(json.dumps(replay(args.checker_dir), indent=2))


if __name__ == "__main__":
    main()
