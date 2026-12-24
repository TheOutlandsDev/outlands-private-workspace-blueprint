#!/usr/bin/env python3
"""Run the pinned Windows hardware event parser CLI on fictional files."""

import argparse
from codecs import BOM_UTF8
from hashlib import sha256
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parent / "fixtures"
PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "sentinel_monitor/__init__.py": (53, "a1a85381981a317be9c08020ec5be0947ca49044557b551703128ffd42035cde"),
    "sentinel_monitor/__main__.py": (1457, "8e5aaff2d704f3aed0ae32dff4344c1e5b71a8b821dc114500a9923037216759"),
    "sentinel_monitor/event_payload.py": (2928, "31cd2b514b63fd461157fb0cd6315915b332fd266489caa762c7980c59ed1eb9"),
    "sentinel_monitor/models.py": (357, "bd070ce8f13c5c0f4cd3ea4ada7902d1b48b016f89758c988f9c61793bfd4932"),
}
EXPECTED = {
    "mixed-events.json": {"events": [
        {
            "channel": "System", "record_id": 72, "timestamp": "2042-06-08T12:00:02+00:00",
            "category": "WHEA PCIe", "severity": "warning", "provider": "Microsoft-Windows-WHEA-Logger",
            "event_id": 17, "message": "Fictional corrected PCIe event.",
        },
        {
            "channel": "System", "record_id": 11, "timestamp": "2042-06-08T12:00:00+00:00",
            "category": "NVIDIA driver", "severity": "critical", "provider": "nvlddmkm",
            "event_id": 14, "message": "Fictional graphics driver event.",
        },
    ]},
    "single-event.json": {"events": [
        {
            "channel": "System", "record_id": 24, "timestamp": "2042-06-08T12:00:03+00:00",
            "category": "Display reset", "severity": "warning", "provider": "Display",
            "event_id": 4101, "message": "Fictional display reset.",
        },
    ]},
    "malformed-json.txt": None,
}
INVALID_JSON = b"error: invalid or overly nested JSON\n"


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
        require(stat.S_ISREG(original.lstat().st_mode), f"Expected a regular parser file: {name}")
        with original.open("rb") as handle:
            data = handle.read(size + 1)
        require(len(data) == size and sha256(data).hexdigest() == digest,
                f"Public parser file differs from its pin: {name}")
        staged = destination / name
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes(data)


def replay(source):
    fixtures_before = fingerprint(FIXTURES)
    require(fixtures_before.keys() == {".", *EXPECTED}, "Expected exactly three fictional fixtures.")
    reports = {}
    with TemporaryDirectory(prefix="windows-hardware-event-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        inputs = scratch / "inputs"
        inputs.mkdir()
        stage_runtime(source, runtime)
        for name in EXPECTED:
            payload = (FIXTURES / name).read_bytes()
            if name == "single-event.json":
                payload = BOM_UTF8 + payload
            (inputs / name).write_bytes(payload)
        staged_before = fingerprint(scratch)

        for name, expected in EXPECTED.items():
            run = subprocess.run(
                [sys.executable, "-E", "-s", "-B", "-m", "sentinel_monitor", "--input", str(inputs / name)],
                cwd=runtime, env={"LC_ALL": "C.UTF-8", "PATH": str(inputs)},
                stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            require(fingerprint(FIXTURES) == fixtures_before and fingerprint(scratch) == staged_before,
                    f"{name}: a fixture, staged input, or parser file changed.")
            if expected is None:
                expected_cli = (2, b"", INVALID_JSON)
            else:
                expected_cli = (0, (json.dumps(expected, indent=2, allow_nan=False) + "\n").encode("ascii"), b"")
            require((run.returncode, run.stdout, run.stderr) == expected_cli,
                    f"{name}: report, error, or exit code differed from the seeded result.")
            reports[Path(name).stem] = dict(exit_code=run.returncode, report=json.loads(run.stdout) if run.stdout else None,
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
