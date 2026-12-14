"""Verify fixture mount dependencies and replay synthetic startup events."""

import json
import os
from pathlib import Path
import re
import socket
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
UNITS = HERE / "units"
SERVICE = "ferndepot.service"
MOUNT = "var-lib-ferndepot.mount"
RECEIPT = "started.txt"
FALLBACK = b"Fictional fallback contents.\n"


def execute(lab, *args, environment=None):
    env = {"HOME": str(lab), "PATH": os.defpath, "LC_ALL": "C"}
    result = subprocess.run(
        args, cwd=lab, env=env | (environment or {}),
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, timeout=12,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Fixture {args[0]} returned {result.returncode}.")
    return result.stdout


def verify_units(lab):
    output = execute(
        lab, "systemd-analyze", "--man=no", "verify", UNITS / SERVICE, UNITS / MOUNT,
        environment={"SYSTEMD_UNIT_PATH": str(UNITS), "SYSTEMD_LOG_LEVEL": "debug",
                     "SYSTEMD_LOG_TARGET": "console", "SYSTEMD_COLORS": "0"},
    )
    units = re.split(r"(?m)^\s*-> Unit ", output)
    service = next((section for section in units if section.startswith(SERVICE + ":")), "")
    for relation in ("Requires", "After"):
        if not re.search(rf"(?m)^\s*{relation}: {re.escape(MOUNT)}(?:\s|$)", service):
            raise RuntimeError(f"Fixture service is missing the mount's {relation} dependency.")
    return {"mount_required": True, "mount_ordered_before_service": True}


def replay_case(lab, events):
    lab.mkdir()
    backing = lab / "mounted-storage"
    fallback = lab / "state"
    backing.mkdir()
    fallback.mkdir()
    sentinel = fallback / "fallback.txt"
    sentinel.write_bytes(FALLBACK)
    requested = False
    mount_state = "pending"
    starts = 0
    trace = []

    try:
        for event in events:
            if event == "start_requested":
                requested = True
            elif event == "mount_ready":
                if mount_state == "pending":
                    execute(lab, "mount", "--bind", backing, fallback)
                    mount_state = "ready"
            elif event == "mount_failed":
                if mount_state != "pending":
                    raise ValueError("Mount failure must follow pending storage.")
                mount_state = "failed"
            else:
                raise ValueError("Unrecognized fixture startup event.")

            if requested and mount_state == "ready" and starts == 0:
                if not fallback.samefile(backing):
                    raise RuntimeError("The fixture mount is not exposing the expected backing directory.")
                with (fallback / RECEIPT).open("xb") as output:
                    output.write(b"Fictional service started.\n")
                starts += 1

            if starts:
                trace.append("started")
            elif not requested:
                trace.append("idle")
            elif mount_state == "failed":
                trace.append("blocked")
            else:
                trace.append("waiting_for_mount")
    finally:
        if mount_state == "ready":
            execute(lab, "umount", fallback)

    contents = sorted(path.name for path in fallback.iterdir())
    return {
        "trace": trace,
        "start_calls": starts,
        "mounted_writes": int((backing / RECEIPT).is_file()),
        "fallback_unchanged": contents == [sentinel.name] and sentinel.read_bytes() == FALLBACK,
    }


def main():
    if ({name for _, name in socket.if_nameindex()} != {"lo"}
            or Path("/proc/net/route").read_text().splitlines()[1:]):
        raise SystemExit("Use run.sh to enter a loopback-only network namespace.")
    try:
        seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="mount-startup-fixture-", dir="/tmp") as scratch:
            lab = Path(scratch)
            units = verify_units(lab)
            results = {case: replay_case(lab / case, fixture["events"])
                       for case, fixture in seed["cases"].items()}
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        raise SystemExit("Replay failed while preparing or verifying the fictional fixture.") from None

    expected = {case: fixture["expected"] for case, fixture in seed["cases"].items()}
    passed = results == expected and len(results) == 3
    print(json.dumps({"result": "PASS" if passed else "FAIL", "units": units, "cases": results}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
