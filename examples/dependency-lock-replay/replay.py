"""Replay conversion of fictional pip installation reports to hashed pins."""

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory


PROJECT_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?")
RELEASE_VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*))*")
SHA256 = re.compile(r"[0-9a-fA-F]{64}")


class LockError(ValueError):
    """A report cannot be represented by the replay's pinned requirements."""


def read_project(entry):
    try:
        name = entry["metadata"]["name"]
        version = entry["metadata"]["version"]
        direct = entry["is_direct"]
    except (KeyError, TypeError):
        raise LockError("INVALID_PROJECT") from None
    if (not isinstance(name, str) or not PROJECT_NAME.fullmatch(name)
            or not isinstance(version, str) or not RELEASE_VERSION.fullmatch(version)):
        raise LockError("INVALID_PROJECT")
    if direct is not False:
        raise LockError("UNSUPPORTED_DIRECT_REQUIREMENT")
    return re.sub(r"[-_.]+", "-", name).lower(), version


def read_sha256(entry):
    try:
        digest = entry["download_info"]["archive_info"]["hashes"]["sha256"]
    except (KeyError, TypeError):
        raise LockError("MISSING_SHA256") from None
    if not isinstance(digest, str) or not SHA256.fullmatch(digest):
        raise LockError("INVALID_SHA256")
    return digest.lower()


def build_lock(report):
    """Validate every entry before returning the complete lock text."""
    if not isinstance(report, dict) or report.get("version") != "1":
        raise LockError("UNSUPPORTED_REPORT_VERSION")
    entries = report.get("install")
    if not isinstance(entries, list) or not entries:
        raise LockError("NO_INSTALL_ENTRIES")

    pins = {}
    for entry in entries:
        name, version = read_project(entry)
        digest = read_sha256(entry)
        if name in pins:
            previous_version, previous_digest = pins[name]
            if previous_version != version:
                raise LockError("VERSION_CONFLICT")
            if previous_digest != digest:
                raise LockError("HASH_CONFLICT")
        pins[name] = (version, digest)

    return "".join(
        f"{name}=={version} --hash=sha256:{digest}\n"
        for name, (version, digest) in sorted(pins.items())
    )


def write_lock(report, destination):
    text = build_lock(report)
    with destination.open("xb") as lockfile:
        lockfile.write(text.encode("ascii"))


def run_case(case, destination):
    try:
        write_lock(case["report"], destination)
    except LockError as error:
        result = {"status": "blocked", "reason": str(error), "lockfile_created": destination.exists()}
    else:
        result = {
            "status": "written",
            "lockfile_created": True,
            "lockfile": destination.read_bytes().decode("ascii"),
        }
    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    fixture = Path(__file__).with_name("seed.json")
    cases = json.loads(fixture.read_text(encoding="utf-8"))["cases"]
    with TemporaryDirectory(prefix="dependency-lock-replay-") as directory:
        scratch = Path(directory)
        results = [
            run_case(case, scratch / f"requirements-{index}.txt")
            for index, case in enumerate(cases, start=1)
        ]
    print(json.dumps({"cases": results, "scratch_removed": not scratch.exists()}, indent=2))


if __name__ == "__main__":
    main()
