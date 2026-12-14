"""Preview snapshot retention in a disposable Restic repository."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory


SEED = Path(__file__).with_name("seed.json")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run_restic(restic, lab, *args):
    result = subprocess.run(
        [restic, "--repo", lab / "repository", "--password-file", lab / "password",
         "--no-cache", *args],
        cwd=lab, env={"HOME": str(lab / "empty-home"), "PATH": os.defpath,
                      "LC_ALL": "C", "TZ": "UTC"},
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
    )
    require(result.returncode == 0, f"Restic {args[0]} returned {result.returncode}.")
    return result.stdout


def seed_repository(restic, lab, snapshots, payload):
    (lab / "empty-home").mkdir()
    password = lab / "password"
    password.touch(mode=0o600, exist_ok=False)
    password.write_text(secrets.token_hex(24) + "\n", encoding="ascii")
    run_restic(restic, lab, "init", "--repository-version", "2")

    labels = {}
    for snapshot in snapshots:
        label = snapshot["label"]
        payload.write_text(f"Fictional Lantern Quay report {label}\n", encoding="utf-8")
        output = run_restic(restic, lab, "backup", "--json", "--time", snapshot["time"],
                            "--host", snapshot["host"], payload)
        records = [json.loads(line) for line in output.splitlines()]
        summaries = [row for row in records if row.get("message_type") == "summary"]
        require(len(summaries) == 1, "Expected one snapshot summary.")
        labels[summaries[0]["snapshot_id"]] = label

    require(len(labels) == len(snapshots) == len(set(labels.values())),
            "Expected distinct fixture snapshots and labels.")
    return labels


def inventory(restic, lab):
    snapshots = json.loads(run_restic(restic, lab, "snapshots", "--json"))
    return sorted(snapshots, key=lambda row: row["id"])


def preview_groups(output, labels, payload):
    groups = {}
    for group in json.loads(output):
        host = group["host"]
        require(host not in groups and group["paths"] == [str(payload)],
                "Unexpected host or path grouping.")
        groups[host] = {
            action: sorted(labels[row["id"]] for row in group[action] or [])
            for action in ("keep", "remove")
        }
    return groups


def replay(restic, lab, seed):
    payload = lab / "lantern-quay.txt"
    labels = seed_repository(restic, lab, seed["snapshots"], payload)
    baseline = inventory(restic, lab)
    require(len(baseline) == len(labels) and {row["id"] for row in baseline} == labels.keys(),
            "The snapshot inventory differs from the seeded set.")
    expected_hosts = {row["label"]: row["host"] for row in seed["snapshots"]}
    for row in baseline:
        require(row["hostname"] == expected_hosts[labels[row["id"]]] and
                row["paths"] == [str(payload)], "Unexpected seeded snapshot host or path.")

    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        host_filter = ["--host", case["host"]] if "host" in case else []
        before = inventory(restic, lab)
        require(before == baseline, f"{name}: pre-preview inventory differs from the baseline.")
        output = run_restic(restic, lab, "forget", "--dry-run", "--json",
                            "--group-by", "host,paths", "--keep-last", str(case["keep_last"]),
                            *host_filter)
        after = inventory(restic, lab)
        require(after == before, f"{name}: preview changed the snapshot inventory.")

        groups = preview_groups(output, labels, payload)
        require(groups == case["expected_groups"], f"{name}: keep or remove lists differ from the seed.")
        removed = {label for group in groups.values() for label in group["remove"]}
        decision = "REJECT" if seed["protected_snapshot"] in removed else "ACCEPT"
        require(decision == case["expected_decision"], f"{name}: unexpected retention decision.")
        outcomes[name] = {
            "groups": groups,
            "decision": decision,
            "snapshot_inventory": {"before": len(before), "after": len(after), "unchanged": True},
        }
    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restic", required=True, type=Path, help="path to the Restic executable")
    args = parser.parse_args()
    try:
        restic = args.restic.resolve(strict=True)
        seed = json.loads(SEED.read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="restic-retention-", dir="/tmp") as scratch:
            cases = replay(restic, Path(scratch), seed)
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, subprocess.TimeoutExpired):
        raise SystemExit("Replay failed while preparing the fixture or reading Restic output.") from None
    print(json.dumps({"result": "PASS", "cases": cases}, indent=2))


if __name__ == "__main__":
    main()
