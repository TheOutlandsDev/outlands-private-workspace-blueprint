#!/usr/bin/env python3
"""Check exact fixed-bin reliability reports from the pinned public CLI on fictional declarations."""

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
    "bins.py": (4410, "cd0da563bcdcbf54e658f5a3f95da553dea8f9c1d9e332cd7b87d9c87d044321"),
    "probability_core.py": (5330, "692564bdffc9d8adc05bebedab13604a5211adb6c66aa0d6deb978c19bce91c3"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2237, "2c79b7fa8dcb2d6fe5c51dc432590e120049e7320cc8ff229dbea20ae823de71"),
}
CASES = ("valid-bins", "gap-between-bins", "missing-outcome")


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
                f"Pinned public reporter file did not match: {name}")
        (runtime / name).write_bytes(data)


def accounted(rows):
    return dict(input_rows=rows, accepted_records=rows, duplicate_rows=0,
                conflict_rows=0, rejected_rows=0)


def fraction(numerator, denominator):
    return dict(numerator=numerator, denominator=denominator,
                exact_fraction=f"{numerator}/{denominator}")


def case_result(identifier, probability, label, squared_error, *, outcome_present=True):
    return dict(id=identifier, prediction_present=True, outcome_present=outcome_present,
                probability=probability, label=label, squared_error=squared_error)


def expected_report(case, raw):
    request = json.loads(raw)
    gap = case == "gap-between-bins"
    missing = case == "missing-outcome"
    pins = {"contract_sha256": digest(canonical_json(request["contract"]))}
    for section in ("cohort", "predictions", "outcomes"):
        rows = sorted(request[section], key=lambda row: row["id"])
        pins[f"{section}_sha256"] = digest(canonical_json(rows))

    lower = dict(id="lower-band", lower="0", upper="0.4" if gap else "0.5")
    upper = dict(id="upper-band", lower="0.5", upper="1")
    bins = [lower, upper]
    bins_pin = digest(canonical_json(bins))
    bin_assessment = dict(
        ordered_bins=bins, overlaps=[], valid_partition=not gap,
        gaps=[dict(lower=fraction(2, 5), upper=fraction(1, 2))] if gap else [],
    )
    assessment = dict(
        cases=[
            case_result("bench-a", "0.75", "fault", fraction(1, 16)),
            case_result("bench-b", "0.25", "normal", fraction(1, 16)),
            case_result("bench-c", "0.5", "fault", fraction(1, 4)),
            case_result("bench-d", "0", None, None, outcome_present=False)
            if missing else case_result("bench-d", "0", "normal", fraction(0, 1)),
        ],
        cohort_cases=4, missing_predictions=[], unknown_probabilities=[],
        missing_outcomes=["bench-d"] if missing else [], unknown_outcomes=[], complete=not missing,
    )
    metrics, report_pin = None, None
    if gap:
        issues = [dict(side="bins", row=0, code="BIN_DOMAIN_GAP")]
    elif missing:
        issues = [dict(side="coverage", row=0, code="OUTCOME_MISSING")]
    else:
        issues = []
        metrics = dict(
            cohort_cases=4, empty_bins=[], weighted_absolute_bin_gap=fraction(1, 4),
            bins=[
                dict(id="lower-band", cases=2, case_ids=["bench-b", "bench-d"], positives=0,
                     mean_probability=fraction(1, 8), positive_fraction=fraction(0, 1),
                     signed_gap=fraction(-1, 8), absolute_gap=fraction(1, 8)),
                dict(id="upper-band", cases=2, case_ids=["bench-a", "bench-c"], positives=2,
                     mean_probability=fraction(5, 8), positive_fraction=fraction(1, 1),
                     signed_gap=fraction(3, 8), absolute_gap=fraction(3, 8)),
            ],
        )
        report_pin = digest(canonical_json(dict(evaluation_sha256=digest(canonical_json(pins)),
                                                bins_sha256=bins_pin)))

    return dict(
        format="outlands-reliability-bin-report-v1",
        status="REVIEW_REQUIRED" if issues else "PASS",
        input_sha256=digest(raw), issues=issues,
        assessment=assessment, bin_assessment=bin_assessment, metrics=metrics,
        counts=dict(cohort=accounted(4), predictions=accounted(4),
                    outcomes=accounted(3 if missing else 4), bins=accounted(2)),
        bins_sha256=bins_pin, report_sha256=report_pin,
        declarations_independently_verified=False, content_privacy_verified=False,
        execution_authorized=False, target_changes_performed=False,
        probability_interpretation_verified=False, label_truth_verified=False,
        cohort_independence_verified=False, calibration_established=False,
        model_fitted=False, model_updated=False, inference_performed=False,
        artifact_bytes_verified=False, **pins,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="fixed-bin-reliability-replay-") as directory:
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
                [sys.executable, "-E", "-s", "-B", "bins.py", "--input", str(fixture)],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == scratch_before,
                    f"{case}: replay files changed.")
            expected = expected_report(case, raw)
            exit_code = 0 if expected["status"] == "PASS" else 1
            require(run.returncode == exit_code and not run.stderr, f"{case}: unexpected exit or stderr.")
            report = json.loads(run.stdout)
            require(canonical_json(report) == canonical_json(expected),
                    f"{case}: reporter output differed from the seeded contract.")
            results[case] = {"exit_code": exit_code, "report": report}

    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(result="PASS", cases=results, fixtures_unchanged=True,
                runtime_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reporter-dir", type=Path, required=True,
                        help="Directory containing the pinned public reporter files")
    args = parser.parse_args()
    print(json.dumps(replay(args.reporter_dir), indent=2))


if __name__ == "__main__":
    main()
