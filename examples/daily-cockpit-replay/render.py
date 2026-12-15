"""Render the self-contained Daily Cockpit from checked-in fictional snapshots."""
import argparse
from base64 import b64encode
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from string import Template
import sys


HERE = Path(__file__).resolve().parent
METRICS = {"due_tasks", "open_incidents", "held_workers"}
TIMESTAMP = "%Y-%m-%dT%H:%M:%SZ"


def read_snapshots():
    snapshots = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    if not isinstance(snapshots, list) or len(snapshots) != 3:
        raise ValueError("Expected three fictional snapshots.")
    last = ""
    for snapshot in snapshots:
        if not isinstance(snapshot, dict) or set(snapshot) != {"at", "counts"}:
            raise ValueError("A snapshot needs a UTC timestamp and counts.")
        at, counts = snapshot["at"], snapshot["counts"]
        if datetime.strptime(at, TIMESTAMP).strftime(TIMESTAMP) != at or at <= last:
            raise ValueError("Snapshots must use increasing UTC timestamps.")
        if not isinstance(counts, dict) or not counts.keys() <= METRICS:
            raise ValueError("Unknown metric in the snapshot.")
        if any(type(value) is not int or not 0 <= value <= (1 << 53) - 1 for value in counts.values()):
            raise ValueError("Snapshot counts must be nonnegative safe integers.")
        last = at
    return snapshots


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        script = (HERE / "cockpit.js").read_text(encoding="utf-8")
        digest = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        snapshots = json.dumps(read_snapshots(), separators=(",", ":")).replace("<", "\\u003c")
        template = Template((HERE / "dashboard.html").read_text(encoding="utf-8"))
        page = template.substitute(script_digest=digest, snapshots=snapshots, cockpit_script=script)
    except (OSError, ValueError, KeyError, TypeError):
        print("Daily Cockpit could not render its example assets or fictional snapshots.", file=sys.stderr)
        return 1
    print(page)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
