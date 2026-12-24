#!/usr/bin/env python3
"""Run the pinned assessor on three fictional hardware event sequences."""

import argparse
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parent / "fixtures"
CLOCK_START = datetime(2042, 6, 8, 12, tzinfo=UTC)
PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "sentinel_monitor/__init__.py": (59, "facd21151125c0b0213d4e44a03273150089ada7cf11cd3e6d25d8d8037b540a"),
    "sentinel_monitor/diagnostic_engine.py": (18032, "be9ea19a6f8e65a67051f7b768a7a5cd6a11d08a11177179534e71bd04641e1c"),
    "sentinel_monitor/models.py": (3945, "777d3765805f8999114a87fde46af278bc967e5cb8642cc9cad8a2ed1490577b"),
}
EVENT_TITLE = "New WHEA PCIe error detected"
EVENT_EVIDENCE = ("2042-06-08 12:00:00 | Fictional WHEA provider Event 17", "Fictional corrected PCIe event.")
REPLAY_TITLE = "Active PCIe replay increase detected"
UNAVAILABLE_TITLE = "Diagnostic source temporarily unavailable"
UNAVAILABLE_EVIDENCE = ("NVIDIA PCIe replay counters unavailable; automatic retry active",)
WAITING = "Waiting for consecutive clean diagnostic samples."


def assessment(status, severity, title, confidence, evidence, verification, *,
               auto_cleared=False, automatic_action_taken=False):
    return dict(status=status, severity=severity, title=title, confidence=confidence, evidence=evidence,
                verification=verification, auto_cleared=auto_cleared,
                automatic_action_taken=automatic_action_taken)


def sample_verification(counter):
    return f"GPU 0 replay={counter}; Windows diagnostics: Active: Fictional fixture"


EXPECTED = {
    "rising-counter": (
        assessment("monitoring", "warning", "Historical non-zero PCIe replay counter", "Medium",
                   ("GPU 0 replay counter is 7",), f"Clean verification sample 1/2. {sample_verification(7)}"),
        assessment("active", "critical", REPLAY_TITLE, "High",
                   ("GPU 0 PCIe replay counter increased 7 -> 8",), WAITING),
    ),
    "event-recovery": (
        assessment("active", "critical", EVENT_TITLE, "High", EVENT_EVIDENCE, WAITING),
        assessment("monitoring", "warning", f"Verifying recovery: {EVENT_TITLE}", "High", EVENT_EVIDENCE,
                   f"Clean verification sample 1/2. {sample_verification(0)}"),
        assessment("resolved", "normal", f"Recovered: {EVENT_TITLE}", "High", EVENT_EVIDENCE,
                   sample_verification(0), auto_cleared=True),
    ),
    "interrupted-recovery": (
        assessment("normal", "normal", "No active or historical hardware finding", "High", (), sample_verification(0)),
        assessment("active", "critical", REPLAY_TITLE, "High",
                   ("GPU 0 PCIe replay counter increased 0 -> 1",), WAITING),
        assessment("monitoring", "warning", f"Verifying recovery: {REPLAY_TITLE}", "High",
                   ("GPU 0 PCIe replay counter increased 0 -> 1",),
                   f"Clean verification sample 1/2. {sample_verification(1)}"),
        assessment("active", "warning", UNAVAILABLE_TITLE, "High", UNAVAILABLE_EVIDENCE,
                   WAITING, automatic_action_taken=True),
        assessment("monitoring", "warning", f"Verifying recovery: {UNAVAILABLE_TITLE}", "High", UNAVAILABLE_EVIDENCE,
                   f"Clean verification sample 1/2. {sample_verification(1)}", automatic_action_taken=True),
        assessment("resolved", "normal", f"Recovered: {UNAVAILABLE_TITLE}", "High", UNAVAILABLE_EVIDENCE,
                   sample_verification(1), auto_cleared=True, automatic_action_taken=True),
    ),
}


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
    for name, (size, digest) in PINNED_FILES.items():
        original = source / name
        require(stat.S_ISREG(original.lstat().st_mode), f"Expected a regular assessor file: {name}")
        with original.open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and sha256(data).hexdigest() == digest,
                f"Public assessor file differs from its pin: {name}")
        staged = destination / name
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes(data)


def run_case(case, path):
    from sentinel_monitor.diagnostic_engine import DiagnosticEngine
    from sentinel_monitor.models import GpuReading, HardwareEvent, SystemSnapshot

    samples = json.loads(path.read_bytes())
    expected = EXPECTED[case]
    require(len(samples) == len(expected), f"{case}: unexpected sample count.")
    engine = DiagnosticEngine(auto_clear_samples=2, session_started=CLOCK_START)
    results = []
    for second, (sample, target) in enumerate(zip(samples, expected, strict=True)):
        now = CLOCK_START + timedelta(seconds=second)
        counter = sample["pcie_replays"]
        gpu = GpuReading(
            index=0, uuid="GPU-FICTIONAL-CEDAR", name="Fictional GPU Cedar", temperature_c=None,
            utilization_percent=None, memory_utilization_percent=None, memory_used_mb=None,
            memory_total_mb=None, power_draw_w=None, power_limit_w=None, fan_percent=None,
            pstate="", graphics_clock_mhz=None, memory_clock_mhz=None, pcie_replays_since_reset=counter,
        )
        event = sample.get("event")
        events = [] if event is None else [HardwareEvent(timestamp=now, **event)]
        snapshot = SystemSnapshot(
            timestamp=now, cpu_percent=0, per_cpu_percent=[], cpu_frequency_mhz=None,
            memory_total_bytes=0, memory_used_bytes=0, memory_available_bytes=0, memory_percent=0,
            swap_total_bytes=0, swap_used_bytes=0, swap_percent=0, disks=[], disk_read_bps=0,
            disk_write_bps=0, network_receive_bps=0, network_send_bps=0, gpus=[gpu],
            hardware_sensors=[], processes=[], uptime_seconds=float(second),
            source_status={"Windows diagnostics": "Active: Fictional fixture"}, hardware_events=events,
        )
        report = engine.evaluate(snapshot)
        observed = {key: getattr(report, key) for key in target}
        require(observed == target, f"{case}: assessment differed at second {second}.")
        results.append(dict(second=second, pcie_replays=counter, **observed))
    return results


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    names = {f"{case}.json" for case in EXPECTED}
    require(fixtures_before.keys() == {"."} | names, "Expected exactly three fictional fixtures.")

    with TemporaryDirectory(prefix="hardware-event-assessment-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        inputs.mkdir()
        stage_runtime(source, runtime)
        for name in sorted(names):
            (inputs / name).write_bytes((FIXTURES / name).read_bytes())
        staged_before = fingerprint(scratch)

        sys.path.insert(0, str(runtime))
        try:
            reports = {}
            for case in EXPECTED:
                reports[case] = run_case(case, inputs / f"{case}.json")
                require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == staged_before,
                        f"{case}: a fixture, staged input, or assessor file changed.")
        finally:
            sys.path.remove(str(runtime))

    require(not scratch.exists(), "Temporary assessor and fixture staging was not removed.")
    return dict(result="PASS", clock_start=CLOCK_START.isoformat(), cases=reports,
                fixtures_unchanged=True, staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assessor-dir", type=Path, required=True, help="Directory of pinned public assessor files")
    args = parser.parse_args()
    print(json.dumps(replay(args.assessor_dir), indent=2))


if __name__ == "__main__":
    main()
