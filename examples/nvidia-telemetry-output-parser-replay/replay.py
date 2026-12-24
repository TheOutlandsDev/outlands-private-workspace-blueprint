#!/usr/bin/env python3
"""Run the pinned NVIDIA parser CLI on three fictional saved inputs."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parent / "fixtures"
FIXTURE_NAMES = {"two-gpus.csv", "reversed-counters.txt", "partial.csv", "invalid-utf8.hex"}
PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "sentinel_monitor/__init__.py": (39, "6d9732ee2fbe58a8d4474e4780ab8d7fce48859280d1d58d6963b107fa5d52e7"),
    "sentinel_monitor/__main__.py": (1763, "ecf4bf1b56a42e6a60e89c444b199f3da836bffd056cc2c623c908c739193216"),
    "sentinel_monitor/collectors/__init__.py": (47, "19a487105939401844d574d2e69c7ded725cbe777eadb7b69db9b3718baf8797"),
    "sentinel_monitor/collectors/nvidia.py": (5990, "421bfacd89c72bfde3022a6b80cb535b6a322c9961295ca174b29f2b1b910640"),
    "sentinel_monitor/models.py": (944, "df567075b244473c2e1cc64c19f1530f2cb7c2e8b72f0419d814ce920701b475"),
}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def fingerprint(root):
    records = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        regular = stat.S_ISREG(info.st_mode)
        require(regular or stat.S_ISDIR(info.st_mode), "Unexpected file type in replay.")
        digest = sha256(path.read_bytes()).hexdigest() if regular else None
        records[path.relative_to(root).as_posix()] = (info.st_mode, info.st_mtime_ns, digest)
    return records


def stage_runtime(source, destination):
    for name, (size, digest) in PINNED_FILES.items():
        original = source / name
        require(stat.S_ISREG(original.lstat().st_mode), f"Expected a regular parser file: {name}")
        with original.open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and sha256(data).hexdigest() == digest,
                f"Public parser file differs from its pin: {name}")
        staged = destination / name
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes(data)


def gpu(index, label, name, bus, driver_model, *, temperature, utilization,
        memory_utilization, memory_used, memory_total, power, power_limit,
        fan, graphics_clock, memory_clock, replays):
    return dict(
        index=index, uuid=f"GPU-FICTIONAL-{label}", name=name, temperature_c=temperature,
        utilization_percent=utilization, memory_utilization_percent=memory_utilization,
        memory_used_mb=memory_used, memory_total_mb=memory_total, power_draw_w=power,
        power_limit_w=power_limit, fan_percent=fan, pstate="P8", graphics_clock_mhz=graphics_clock,
        memory_clock_mhz=memory_clock, serial=f"FICTIONAL-{label}", pci_bus_id=bus,
        driver_version="999.10", driver_model_current=driver_model, driver_model_pending=driver_model,
        pcie_replays_since_reset=replays,
    )


TWO_GPUS = dict(
    readings=[
        gpu(0, "ALDER", "Fictional GPU, Alder", "00000000:dA:00.0", "TCC",
            temperature=47.0, utilization=16.0, memory_utilization=4.0, memory_used=256.0,
            memory_total=4096.0, power=54.5, power_limit=150.0, fan=32.0,
            graphics_clock=420.0, memory_clock=1400.0, replays=7),
        gpu(1, "BIRCH", "Fictional GPU Birch", "00000000:DB:00.0", "WDDM",
            temperature=51.0, utilization=20.0, memory_utilization=7.0, memory_used=512.0,
            memory_total=8192.0, power=62.5, power_limit=175.0, fan=35.0,
            graphics_clock=480.0, memory_clock=1600.0, replays=0),
    ],
    status="Active: 2 NVIDIA GPU(s) | driver 999.10 | TCC/WDDM | PCIe replay GPU 0=7 GPU 1=0",
)
PARTIAL = dict(
    readings=[
        gpu(2, "CEDAR", "Fictional GPU Cedar", "00000000:DC:00.0", "WDDM",
            temperature=None, utilization=None, memory_utilization=None, memory_used=None,
            memory_total=0.0, power=None, power_limit=175.0, fan=35.0,
            graphics_clock=480.0, memory_clock=1600.0, replays=None),
    ],
    status="Active: 1 NVIDIA GPU(s) | driver 999.10 | WDDM",
)


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    require(fixtures_before.keys() == {"."} | FIXTURE_NAMES, "Expected exactly four fictional fixture files.")

    reports = {}
    with TemporaryDirectory(prefix="nvidia-telemetry-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        inputs.mkdir()
        stage_runtime(source, runtime)
        for name in sorted(FIXTURE_NAMES - {"invalid-utf8.hex"}):
            (inputs / name).write_bytes((FIXTURES / name).read_bytes())
        invalid = bytes.fromhex((FIXTURES / "invalid-utf8.hex").read_text(encoding="ascii"))
        (inputs / "invalid-utf8.csv").write_bytes(invalid)
        staged_before = fingerprint(scratch)

        cases = (
            ("two-gpus", "two-gpus.csv", ["--replay", str(inputs / "reversed-counters.txt")], 0, TWO_GPUS, b""),
            ("partial", "partial.csv", [], 0, PARTIAL, b""),
            ("invalid-utf8", "invalid-utf8.csv", [], 2, None, b"error: expected UTF-8 input\n"),
        )
        for case, csv, replay_args, exit_code, expected, stderr in cases:
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "-m", "sentinel_monitor",
                 "--csv", str(inputs / csv), *replay_args],
                cwd=runtime, env={"LC_ALL": "C.UTF-8", "PATH": str(inputs)},
                stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            expected_output = b"" if expected is None else (
                json.dumps(expected, indent=2, allow_nan=False) + "\n"
            ).encode("ascii")
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == staged_before,
                    f"{case}: a fixture, staged input, or parser file changed.")
            require((run.returncode, run.stdout, run.stderr) == (exit_code, expected_output, stderr),
                    f"{case}: exit code, report, or error differed from the seeded result.")
            reports[case] = dict(exit_code=run.returncode, report=json.loads(run.stdout) if run.stdout else None,
                                 stderr=run.stderr.decode("ascii").strip())

    require(not scratch.exists(), "Temporary parser and fixture staging was not removed.")
    return dict(result="PASS", cases=reports, fixtures_unchanged=True,
                staged_files_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parser-dir", type=Path, required=True, help="Directory of pinned public parser files")
    args = parser.parse_args()
    print(json.dumps(replay(args.parser_dir), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
