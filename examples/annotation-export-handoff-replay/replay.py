#!/usr/bin/env python3
"""Check exact annotation handoff reports from the pinned public CLI on fictional declarations."""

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
    "handoff.py": (5140, "2cb52ef567b0e04df5a50e42df5295f6e5a819e87ac334f5cb3bdcb34b9f21ee"),
    "visual_core.py": (7979, "a89df16b75f34f3157199b991775bbe17c3b75244c06e86635693cd97c26e62e"),
    "decision_core.py": (3799, "b282a309df588bef6dfc14b61932d35d76559a0e9d459ea077b63a69668f3f81"),
    "toolkit.py": (11013, "4e2d0796728f27175d798a40bbbd06e1cba0133a830b9b3428dcae3cd044312b"),
    "native_windows.py": (18946, "7aa8507dfcfcdba008642d53c9ba6453fd171a3e15327e7f1af7e8d8efc84537"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "ORIGINS.md": (2321, "4dbca0914f1f7a82f9c65409e735b992839653cf9ec86cd111d14f7dc58c77e0"),
}
CASES = ("matching-handoff", "wrong-label-counts", "stale-category-mapping")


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


def accounted(rows):
    return dict(input_rows=rows, accepted_records=rows, duplicate_rows=0,
                conflict_rows=0, rejected_rows=0)


def expected_report(case, raw):
    request = json.loads(raw)
    matches = case == "matching-handoff"
    stale = case == "stale-category-mapping"
    assessment = None
    if stale:
        issues = [dict(side="handoff", row=0, code="SCOPE_PIN_MISMATCH")]
    else:
        failures = [] if matches else ["LABEL_COUNTS_MISMATCH"]
        issues = [dict(side="handoff", row=0, code=code) for code in failures]
        assessment = dict(
            selected_images=["panel-a"], images=1, annotations=2,
            label_counts=dict(filter=1, vent=1), label_to_index=dict(filter=3, vent=7),
            missing_approvals=[], rejected_approvals=[], failed_criteria=failures,
            eligible_for_manual_export_review=matches,
        )

    pins = dict.fromkeys(("images_sha256", "annotations_sha256", "taxonomy_sha256",
                         "categories_sha256", "handoff_sha256"))
    selected_pin = None
    if not stale:
        for section in ("images", "annotations", "categories"):
            records = sorted(request[section], key=lambda row: row["id"])
            pins[f"{section}_sha256"] = digest(canonical_json(records))
        taxonomy = request["taxonomy"]
        taxonomy["labels"].sort()
        pins["taxonomy_sha256"] = digest(canonical_json(taxonomy))
        handoff = request["handoff"]
        handoff["selected_annotations"].sort()
        pins["handoff_sha256"] = digest(canonical_json(handoff))
        if matches:
            annotations = {row["id"]: row for row in request["annotations"]}
            selected = [annotations[name] for name in handoff["selected_annotations"]]
            selected_pin = digest(canonical_json(selected))

    return dict(
        format="outlands-annotation-export-handoff-report-v1",
        status="REVIEW_REQUIRED" if issues else "PASS",
        input_sha256=digest(raw), issues=issues, assessment=assessment,
        counts=dict(images=accounted(1), annotations=accounted(2),
                    categories=accounted(2), approvals=accounted(2)),
        selected_annotations_sha256=selected_pin,
        declarations_independently_verified=False, content_privacy_verified=False,
        execution_authorized=False, target_changes_performed=False,
        artifact_bytes_verified=False, label_truth_verified=False, geometry_verified=False,
        content_geometry_alignment_verified=False, approval_authenticity_verified=False,
        dataset_export_performed=False, **pins,
    )


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    fixture_names = {"."} | {f"{case}.json" for case in CASES}
    require(fixtures_before.keys() == fixture_names, "Expected exactly three fictional fixtures.")
    results = {}
    with TemporaryDirectory(prefix="annotation-export-handoff-replay-") as directory:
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
                [sys.executable, "-E", "-s", "-B", "handoff.py", "--input", str(fixture)],
                cwd=runtime, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == scratch_before,
                    f"{case}: replay files changed.")
            expected = expected_report(case, raw)
            exit_code = 0 if expected["status"] == "PASS" else 1
            require(run.returncode == exit_code and not run.stderr, f"{case}: unexpected exit or stderr.")
            report = json.loads(run.stdout)
            require(canonical_json(report) == canonical_json(expected),
                    f"{case}: checker report differed from the seeded contract.")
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
