#!/usr/bin/env python3
"""Check complete CLI reports from the pinned public annotation agreement tool."""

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
    "agreement.py": (3340, "a985dd728527bdc52bd5ff4d0392a04cdfc3bec7d3ce15e48a0faa05bd138dd6"),
    "dataset_common.py": (1861, "395f316c961e912c6e1ca1cc37c2ec4f899fa7f33a5e3eeb85f4244d61169cee"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2314, "7971d6f5a887b5786262a1375f833a34719c124a91b7fe6bcd23ca545680b1cb"),
}
CASES = ("complete-agreement", "incomplete-disagreement", "stale-review")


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
    return dict(input_rows=rows, accepted_records=rows,
                duplicate_rows=0, conflict_rows=0, rejected_rows=0)


def expected_assessment(case):
    complete = case == "complete-agreement"
    matches = 3 if complete else 2
    agreements = 3 if complete else 1
    ratio = dict(numerator=agreements, denominator=matches,
                 exact_fraction="1/1" if complete else "1/2")
    bench_a = dict(id="bench-a", reviewed_count=2, missing_reviewers=[], labels=["normal"], unanimous=True)
    if complete:
        bench_b = dict(id="bench-b", reviewed_count=2, missing_reviewers=[],
                       labels=["restricted-flow"], unanimous=True)
        bench_c = dict(id="bench-c", reviewed_count=2, missing_reviewers=[], labels=["normal"], unanimous=True)
    else:
        bench_b = dict(id="bench-b", reviewed_count=2, missing_reviewers=[],
                       labels=["normal", "restricted-flow"], unanimous=False)
        bench_c = dict(id="bench-c", reviewed_count=1, missing_reviewers=["reviewer-wren"],
                       labels=["normal"], unanimous=None)
    return dict(
        items=[bench_a, bench_b, bench_c], expected_slots=6,
        reviewed_slots=6 if complete else 5, missing_slots=0 if complete else 1,
        complete_items=3 if complete else 2, disagreement_items=0 if complete else 1,
        pairs=[dict(left="reviewer-lark", right="reviewer-wren", matched_items=matches,
                    agreements=agreements, disagreements=matches - agreements, agreement=ratio)],
        matched_pairs=matches, agreeing_pairs=agreements, pair_weighted_agreement=ratio,
    )


def expected_report(case, raw):
    assessment, items_pin, taxonomy_pin = None, None, None
    issues = []
    review_count = 6
    if case == "stale-review":
        issues.append(dict(side="reviews", row=6, code="ITEM_REVISION_MISMATCH"))
    else:
        assessment = expected_assessment(case)
        if case == "incomplete-disagreement":
            review_count = 5
            issues = [dict(side="reviews", row=0, code=code)
                      for code in ("LABEL_DISAGREEMENTS", "REVIEWS_MISSING")]
        request = json.loads(raw)
        taxonomy = request["taxonomy"]
        taxonomy["labels"].sort()
        items_pin = digest(canonical_json(sorted(request["items"], key=lambda row: row["id"])))
        taxonomy_pin = digest(canonical_json(taxonomy))
    return dict(
        format="outlands-annotation-agreement-report-v1",
        status="REVIEW_REQUIRED" if issues else "PASS",
        input_sha256=digest(raw), issues=issues, assessment=assessment,
        items_sha256=items_pin, taxonomy_sha256=taxonomy_pin,
        counts=dict(items=accounted(3), reviews=accounted(review_count)),
        declarations_independently_verified=False, content_privacy_verified=False,
        execution_authorized=False, target_changes_performed=False,
        artifact_bytes_verified=False, label_truth_verified=False,
        holdout_independence_verified=False, training_performed=False,
        dataset_export_performed=False,
    )


def replay(source):
    fixture_snapshot = fingerprint(FIXTURES)
    expected_fixtures = {"."} | {f"{case}.json" for case in CASES}
    require(fixture_snapshot.keys() == expected_fixtures, "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="annotation-agreement-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        stage_runtime(source, runtime)
        inputs.mkdir()
        for case in CASES:
            fixture = FIXTURES / f"{case}.json"
            (inputs / fixture.name).write_bytes(fixture.read_bytes())
        scratch_snapshot = fingerprint(scratch)

        for case in CASES:
            fixture = inputs / f"{case}.json"
            raw = fixture.read_bytes()
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "agreement.py", "--input", str(fixture)],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixture_snapshot and fingerprint(scratch) == scratch_snapshot,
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
