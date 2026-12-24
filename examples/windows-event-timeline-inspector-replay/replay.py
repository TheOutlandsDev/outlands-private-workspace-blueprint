#!/usr/bin/env python3
"""Replay three fictional saved-event cases with the pinned inspector CLI."""

import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parent / "fixtures"
FIXTURE_NAMES = {"gap-boundary.json", "record-identity.json", "report-privacy.json"}
SOURCE = "input-0001"
REPORT_FILES = ("report.html", "report.json")
PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "THIRD-PARTY-NOTICES.txt": (1112, "ea66fb21eb237be023a7edf918652b412bcf81a139c0f9680e6a9b095a32ba7b"),
    "event_timeline.py": (13067, "b1a66c6d5b37f0b18a31ca35f0d597a16950b7039853af28e67ac6d2bab10c92"),
    "inspection_support.py": (8628, "9999d2ceec55834ffd1f38c16d96e3d9d8b6813f6e672d05e590c372ef7cb1fa"),
    "restricted_xml.py": (7262, "ee03b742ed683d5f7b3fe17cd65b2b81958a8a07ce510dadcb76892da1960daa"),
}
OMITTED = (b"FictionalIdentityComputer", b"FictionalComputerCanary", b"FictionalMessageCanary",
           b"FictionalPayloadCanary", b"FictionalSecurityCanary")


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def fingerprint(root):
    records = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        regular = stat.S_ISREG(info.st_mode)
        require(regular or stat.S_ISDIR(info.st_mode), "Unexpected entry type in replay.")
        digest = sha256(path.read_bytes()).hexdigest() if regular else None
        records[path.relative_to(root).as_posix()] = (info.st_mode, info.st_mtime_ns, digest)
    return records


def stage_runtime(source, destination):
    destination.mkdir()
    for name, (size, digest) in PINNED_FILES.items():
        original = source / name
        require(stat.S_ISREG(original.lstat().st_mode), f"Expected a regular inspector file: {name}")
        with original.open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and sha256(data).hexdigest() == digest,
                f"Public inspector file differs from its pin: {name}")
        (destination / name).write_bytes(data)


def event(position, group, event_id, *, level=None, elapsed="0", delta=None, utc=None, record_id=None):
    row = dict(id=f"event-{position:04d}", source=SOURCE, record_index=position,
               group_id=f"group-{group:04d}", event_id=event_id, level=level,
               elapsed_100ns=elapsed, delta_100ns=delta)
    if utc is not None:
        row.update(time_created_utc=utc, record_id=record_id)
    return row


def group(index, event_id, count, *, level=None, provider=None, channel=None):
    row = dict(id=f"group-{index:04d}", event_id=event_id, version=None, qualifiers=None,
               count=count, levels=[level])
    if provider is not None:
        row.update(provider=provider, provider_guid=None, channel=channel)
    return row


def finding(code, position):
    return dict(code=code, source=SOURCE, record_index=position)


BOUNDARY = dict(
    timeline=[
        event(2, 1, 100, level=4, utc="2042-07-01T12:00:00.1234567Z", record_id="51"),
        event(1, 1, 100, level=4, elapsed="3000000000", delta="3000000000",
              utc="2042-07-01T12:05:00.1234567Z", record_id="52"),
    ],
    groups=[group(1, 100, 2, level=4, provider="Fictional.Sensor", channel="Fictional/System")],
    findings=[], coverage_issues=[], input_order_was_chronological=False,
)
IDENTITY = dict(
    timeline=[event(1, 1, 100), event(2, 1, 100, delta="0"), event(3, 2, 101, delta="0")],
    groups=[group(1, 100, 2), group(2, 101, 1)],
    findings=[finding("DUPLICATE_EXPORTED_RECORD", 2), finding("CONFLICTING_EXPORTED_RECORD_ID", 3)],
    coverage_issues=[], input_order_was_chronological=True,
)
PRIVACY_DEFAULT = dict(
    timeline=[event(1, 1, 301)], groups=[group(1, 301, 1)], findings=[],
    coverage_issues=[finding("UNINSPECTED_EVENT_FIELDS", 1)], input_order_was_chronological=True,
)
PRIVACY_DETAILS = dict(
    PRIVACY_DEFAULT,
    timeline=[event(1, 1, 301, utc="2042-07-01T12:00:00.0000001Z", record_id="24")],
    groups=[group(1, 301, 1, provider="Fictional.Provider<detail>", channel="Fictional/Diagnostic")],
)


def verify_reports(output, expected, staged_input, details):
    require(fingerprint(output).keys() == {".", "MANIFEST.json", *REPORT_FILES},
            f"{output.name}: unexpected report paths.")
    reports = {name: (output / name).read_bytes() for name in REPORT_FILES}
    manifest = json.loads((output / "MANIFEST.json").read_bytes())
    entries = [dict(path=name, bytes=len(data), sha256=sha256(data).hexdigest()) for name, data in reports.items()]
    require(manifest == {"schema_version": 1, "files": entries}, f"{output.name}: report manifest mismatch.")

    raw, page = reports["report.json"], reports["report.html"]
    report = json.loads(raw)
    source_bytes = staged_input.read_bytes()
    observed = dict(schema_version=1, tool="Windows Event Timeline Inspector", input_format="json",
                    inputs=[dict(id=SOURCE, bytes=len(source_bytes), sha256=sha256(source_bytes).hexdigest())],
                    details_included=details, gap_threshold_seconds=300, gaps=[],
                    computer_and_payload_fields_omitted=True, **expected)
    require({field: report.get(field) for field in observed} == observed,
            f"{output.name}: timeline, review findings, metadata, or input hash differed.")
    require(b"<pre>" + escape(raw.decode("utf-8"), quote=True).encode() + b"</pre>" in page,
            f"{output.name}: HTML does not contain the escaped JSON report.")
    require(not any(marker in data for data in reports.values() for marker in OMITTED),
            f"{output.name}: omitted values appeared in a report.")
    if not details:
        markers = (b"Fictional.Provider", b"Fictional/Diagnostic", b"2042-07-01", b"time_created_utc", b"record_id")
        require(not any(marker in data for data in reports.values() for marker in markers),
                f"{output.name}: detail fields appeared in a default report.")
    return report, manifest


def run_inspector(runtime, source, output, expected, *, details=False):
    args = [sys.executable, "-E", "-s", "-B", "event_timeline.py", "--file", str(source),
            "--format", "json", "--gap-seconds", "300", "--output", str(output)]
    if details:
        args.append("--include-details")
    run = subprocess.run(args, cwd=runtime, env={"LC_ALL": "C.UTF-8", "PATH": str(source.parent)},
                         stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
    status = "REVIEW_REQUIRED" if expected["findings"] or expected["coverage_issues"] else "NO_SCOPE_FINDINGS"
    exit_code = int(status == "REVIEW_REQUIRED")
    summary = dict(status=status, events=len(expected["timeline"]), groups=len(expected["groups"]),
                   gaps=0, coverage_issues=len(expected["coverage_issues"]))
    require(run.returncode == exit_code and run.stderr == b"" and json.loads(run.stdout) == summary,
            f"{output.name}: CLI exit or summary differed.")
    report, manifest = verify_reports(output, expected, source, details)
    require(report["status"] == status, f"{output.name}: JSON report status differed.")
    return dict(exit_code=run.returncode, **summary, findings=report["findings"], manifest=manifest)


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    require(fixtures_before.keys() == {".", *FIXTURE_NAMES}, "Expected exactly three fictional fixtures.")
    with TemporaryDirectory(prefix="windows-event-timeline-") as directory:
        scratch = Path(directory).resolve()
        runtime, inputs, outputs = (scratch / name for name in ("runtime", "inputs", "reports"))
        inputs.mkdir()
        outputs.mkdir()
        stage_runtime(source, runtime)
        for name in sorted(FIXTURE_NAMES):
            (inputs / name).write_bytes((FIXTURES / name).read_bytes())
        staged_before = fingerprint(inputs), fingerprint(runtime)

        reports = {
            "gap-boundary": run_inspector(runtime, inputs / "gap-boundary.json", outputs / "gap-boundary", BOUNDARY,
                                          details=True),
            "record-identity": run_inspector(runtime, inputs / "record-identity.json", outputs / "record-identity", IDENTITY),
            "report-privacy": {
                "default": run_inspector(runtime, inputs / "report-privacy.json", outputs / "privacy-default", PRIVACY_DEFAULT),
                "details": run_inspector(runtime, inputs / "report-privacy.json", outputs / "privacy-details", PRIVACY_DETAILS,
                                         details=True),
            },
        }
        require(fingerprint(FIXTURES) == fixtures_before and (fingerprint(inputs), fingerprint(runtime)) == staged_before,
                "A fixture, staged input, or inspector file changed.")
    require(not scratch.exists(), "Temporary inspector, fixture, or report staging was not removed.")
    return dict(result="PASS", cases=reports, report_manifests_verified=4, fixtures_unchanged=True,
                staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspector-dir", type=Path, required=True, help="Directory of pinned public inspector files")
    args = parser.parse_args()
    print(json.dumps(replay(args.inspector_dir), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
