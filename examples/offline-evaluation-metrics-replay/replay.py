#!/usr/bin/env python3
"""Run the pinned public calculator against three fictional confusion matrices."""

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
    "evaluation_metrics.py": (9390, "1d70dcc3dd90ddcf91a003afd3a7f91003671f7dad3236cce47b1e0d220249f3"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "THIRD-PARTY-NOTICES.md": (1583, "44420e9e322f18096bad9bba5997c4bd38f70721d1f2fdfa79e56c32f577100f"),
}
SCOPE_FLAGS = dict(
    model_executed=False,
    network_probed=False,
    input_modified=False,
    ground_truth_verified=False,
    predictions_verified=False,
)


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def ratio(numerator, denominator):
    return dict(
        status="DEFINED" if denominator else "UNDEFINED",
        numerator=numerator,
        denominator=denominator,
    )


def class_metrics(identifier, *, support, tp, fp, fn, precision, recall, f1):
    return dict(
        id=identifier, support=support, true_positive=tp, false_positive=fp,
        false_negative=fn, precision=ratio(*precision), recall=ratio(*recall), f1=ratio(*f1),
    )


def expected_cases():
    scope = dict(
        schema_version=1,
        scope="DECLARED_SINGLE_LABEL_CONFUSION_COUNTS_ONLY",
        orientation="EXPECTED_ROWS_PREDICTED_COLUMNS",
        **SCOPE_FLAGS,
    )
    return {
        "complete-counts": (0, dict(
            status="METRICS_COMPUTED",
            counts=dict(classes=2, observations=20, undefined_metrics=0),
            accuracy=ratio(17, 20),
            classes=[
                class_metrics("class_a", support=10, tp=8, fp=1, fn=2,
                              precision=(8, 9), recall=(8, 10), f1=(16, 19)),
                class_metrics("class_b", support=10, tp=9, fp=2, fn=1,
                              precision=(9, 11), recall=(9, 10), f1=(18, 21)),
            ],
            **scope,
        )),
        "unpredicted-class": (1, dict(
            status="REVIEW_REQUIRED",
            counts=dict(classes=2, observations=3, undefined_metrics=1),
            accuracy=ratio(2, 3),
            classes=[
                class_metrics("class_a", support=2, tp=2, fp=1, fn=0,
                              precision=(2, 3), recall=(2, 2), f1=(4, 5)),
                class_metrics("class_b", support=1, tp=0, fp=0, fn=1,
                              precision=(None, 0), recall=(0, 1), f1=(0, 1)),
            ],
            **scope,
        )),
        "empty-counts": (2, dict(status="ERROR", code="TOTAL_COUNT_INVALID", **SCOPE_FLAGS)),
    }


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


def stage_runtime(source, runtime):
    runtime.mkdir()
    for name, (size, digest) in PINNED_FILES.items():
        path = source / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular public file: {name}")
        with path.open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and sha256(data).hexdigest() == digest,
                f"Pinned public calculator file did not match: {name}")
        (runtime / name).write_bytes(data)


def replay(source):
    cases = expected_cases()
    fixture_snapshot = fingerprint(FIXTURES)
    expected_fixtures = {"."} | {f"{name}.json" for name in cases}
    require(fixture_snapshot.keys() == expected_fixtures,
            "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="evaluation-metrics-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        stage_runtime(source, runtime)
        inputs.mkdir()
        for name in cases:
            fixture = FIXTURES / f"{name}.json"
            (inputs / fixture.name).write_bytes(fixture.read_bytes())
        scratch_snapshot = fingerprint(scratch)

        for name, (exit_code, expected) in cases.items():
            run = subprocess.run(
                [sys.executable, "-I", "-B", "evaluation_metrics.py",
                 "--counts", str(inputs / f"{name}.json")],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixture_snapshot and fingerprint(scratch) == scratch_snapshot,
                    f"{name}: replay files changed.")
            require(run.returncode == exit_code and not run.stderr, f"{name}: unexpected exit or stderr.")
            report = json.loads(run.stdout)
            require(json.dumps(report, sort_keys=True) == json.dumps(expected, sort_keys=True),
                    f"{name}: calculator report differed from the seeded contract.")
            results[name] = {"exit_code": exit_code, "report": report}

    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(
        result="PASS", cases=results, fixtures_unchanged=True,
        runtime_unchanged=True, scratch_removed=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calculator-dir", type=Path, required=True,
                        help="Directory containing the three pinned public files")
    args = parser.parse_args()
    print(json.dumps(replay(args.calculator_dir), indent=2))


if __name__ == "__main__":
    main()
