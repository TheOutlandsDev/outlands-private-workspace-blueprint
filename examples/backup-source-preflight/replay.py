"""Replay a backup source preflight against fictional mountinfo and files."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import stat
import tempfile


FIXTURES = Path(__file__).resolve().parent / "fixtures"


@dataclass(frozen=True)
class Mount:
    mount_id: int
    parent_id: int
    device: str
    root: str
    target: str
    filesystem: str
    source: str


def unescape_field(value):
    return re.sub(r"\\(040|011|012|134)", lambda match: chr(int(match[1], 8)), value)


def read_mountinfo(text):
    mounts = []
    for line in text.splitlines():
        before, after = line.split(" - ", 1)
        fields, filesystem = before.split(), after.split()
        if len(fields) < 6 or len(filesystem) != 3:
            raise ValueError("Incomplete mount record")
        mounts.append(Mount(
            int(fields[0]), int(fields[1]), fields[2], unescape_field(fields[3]),
            unescape_field(fields[4]), filesystem[0], unescape_field(filesystem[1]),
        ))
    if len({mount.mount_id for mount in mounts}) != len(mounts):
        raise ValueError("Repeated mount ID")
    return mounts


def select_mount(mounts, target):
    matches = [mount for mount in mounts if mount.target == target]
    return matches[0] if len(matches) == 1 else None


def matches_identity(mount, root, expected):
    return (
        mount is not None
        and mount.root == root
        and (mount.device, mount.filesystem, mount.source)
        == (expected["device"], expected["filesystem"], expected["source"])
    )


def has_payload(path):
    info = path.lstat()
    return stat.S_ISREG(info.st_mode) and info.st_size > 0


def preflight(mountinfo, expected, export, marker):
    try:
        mounts = read_mountinfo(mountinfo)
    except ValueError:
        return "invalid_mountinfo"

    parent = select_mount(mounts, expected["parent_target"])
    if not matches_identity(parent, expected["parent_root"], expected):
        return "parent_mount_mismatch"
    mounted_export = select_mount(mounts, expected["export_target"])
    if not matches_identity(mounted_export, expected["export_root"], expected):
        return "export_mount_mismatch"
    if mounted_export.parent_id != parent.mount_id:
        return "export_mount_mismatch"

    if not stat.S_ISDIR(export.lstat().st_mode):
        return "export_unavailable"
    marker_path = export / marker["name"]
    if not marker_path.exists() or not stat.S_ISREG(marker_path.lstat().st_mode):
        return "marker_mismatch"
    if marker_path.read_bytes() != marker["text"].encode("utf-8"):
        return "marker_mismatch"
    if not any(has_payload(path) for path in export.rglob("*") if path != marker_path):
        return "empty_export"
    return "source_verified"


def guarded_backup(mountinfo, expected, export, marker, invoke_backup):
    try:
        reason = preflight(mountinfo, expected, export, marker)
    except OSError:
        return "HOLD", "export_unavailable"
    if reason != "source_verified":
        return "HOLD", reason
    invoke_backup(export)
    return "READY", reason


def replay_case(root, seed, case):
    export = root / case["name"]
    export.mkdir()
    marker = seed["marker"]
    (export / marker["name"]).write_text(marker["text"], encoding="utf-8")
    if case["write_payload"]:
        for name, text in seed["payload"].items():
            (export / name).write_text(text, encoding="utf-8")

    calls = []
    mountinfo = (FIXTURES / case["mountinfo"]).read_text(encoding="utf-8")
    decision, reason = guarded_backup(mountinfo, seed["mount"], export, marker, calls.append)
    return {"decision": decision, "reason": reason, "backup_calls": len(calls)}


def main():
    seed = json.loads((FIXTURES / "seed.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="backup-source-preflight-") as scratch:
        root = Path(scratch)
        results = {case["name"]: replay_case(root, seed, case) for case in seed["cases"]}
    expected = {case["name"]: case["expected"] for case in seed["cases"]}
    passed = results == expected
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": results}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
