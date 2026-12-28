"""Evaluate fictional mount and write-probe evidence after a reboot."""

import json
import re
from pathlib import Path

MAX_MOUNT_AGE = 30
SEED = Path(__file__).with_name("seed.json")
BINDING = ("target_id", "volume_id", "mount_id")


def fixture_id(value, kind):
    return isinstance(value, str) and re.fullmatch(
        rf"fixture-{kind}-[a-z0-9]+(?:-[a-z0-9]+)*", value
    ) is not None


def valid_tick(value):
    return type(value) is int and value >= 0


def valid_window(window):
    return (
        isinstance(window, dict)
        and fixture_id(window.get("boot_id"), "boot")
        and fixture_id(window.get("previous_boot_id"), "boot")
        and window["boot_id"] != window["previous_boot_id"]
        and fixture_id(window.get("target_id"), "target")
        and fixture_id(window.get("volume_id"), "volume")
        and fixture_id(window.get("root_volume_id"), "volume")
        and window["volume_id"] != window["root_volume_id"]
        and valid_tick(window.get("boot_started_at"))
        and valid_tick(window.get("evaluated_at"))
        and window["boot_started_at"] <= window["evaluated_at"]
    )


def valid_observation(record):
    return (
        isinstance(record, dict)
        and fixture_id(record.get("boot_id"), "boot")
        and fixture_id(record.get("target_id"), "target")
        and fixture_id(record.get("volume_id"), "volume")
        and fixture_id(record.get("mount_id"), "mount")
        and valid_tick(record.get("observed_at"))
    )


def boot_problem(window, record, label):
    if record["boot_id"] == window["previous_boot_id"]:
        return "PENDING", f"{label}_previous_boot"
    if record["boot_id"] != window["boot_id"]:
        return "HOLD", f"{label}_wrong_boot"
    if not window["boot_started_at"] <= record["observed_at"] <= window["evaluated_at"]:
        return "HOLD", f"{label}_outside_boot_window"
    return None


def evaluate(window, mount, probe):
    """Return the decision supported by one fictional evidence set."""
    if not valid_window(window):
        return "HOLD", "window_malformed"
    if mount is None:
        return "PENDING", "mount_missing"
    if not valid_observation(mount) or mount.get("access") not in ("rw", "ro"):
        return "HOLD", "mount_malformed"
    problem = boot_problem(window, mount, "mount")
    if problem:
        return problem
    if window["evaluated_at"] - mount["observed_at"] > MAX_MOUNT_AGE:
        return "PENDING", "mount_stale"
    if mount["target_id"] != window["target_id"]:
        return "HOLD", "mount_wrong_target"
    if mount["volume_id"] == window["root_volume_id"]:
        return "HOLD", "mount_root_fallback"
    if mount["volume_id"] != window["volume_id"]:
        return "HOLD", "mount_wrong_volume"
    if mount["access"] == "ro":
        return "HOLD", "mount_read_only"

    if probe is None:
        return "PENDING", "probe_missing"
    if not valid_observation(probe) or any(
        type(probe.get(step)) is not bool
        for step in ("write_ok", "readback_ok", "cleanup_ok")
    ):
        return "HOLD", "probe_malformed"
    problem = boot_problem(window, probe, "probe")
    if problem:
        return problem
    if any(probe[key] != mount[key] for key in BINDING):
        return "HOLD", "probe_mount_binding_mismatch"
    if probe["observed_at"] < mount["observed_at"]:
        return "HOLD", "probe_before_mount_observation"
    if not probe["write_ok"]:
        return "HOLD", "probe_write_failed"
    if not probe["readback_ok"]:
        return "HOLD", "probe_readback_failed"
    if not probe["cleanup_ok"]:
        return "HOLD", "probe_cleanup_failed"
    return "VERIFIED", "current_boot_volume_and_probe_verified"


def replay(fixture):
    if not isinstance(fixture, dict) or fixture.get("fictional") is not True:
        raise ValueError("expected a fictional fixture")
    window = fixture["window"]
    cases = fixture["cases"]
    if not isinstance(cases, list) or not cases:
        raise ValueError("expected fixture cases")

    results = []
    case_ids = set()
    for case in cases:
        case_id = case["id"]
        if not fixture_id(case_id, "case") or case_id in case_ids:
            raise ValueError("expected a unique fictional case ID")
        case_ids.add(case_id)
        decision, reason = evaluate(window, case["mount"], case["probe"])
        observed = {"decision": decision, "reason": reason}
        results.append({
            "case": case_id,
            **observed,
            "matches_expected": observed == case["expected"],
        })

    return {
        "fictional_fixture": True,
        "live_checks_performed": False,
        "result": "PASS" if all(row["matches_expected"] for row in results) else "FAIL",
        "cases": results,
    }


def main():
    try:
        result = replay(json.loads(SEED.read_text(encoding="utf-8")))
    except (OSError, KeyError, TypeError, ValueError):
        print(json.dumps({"result": "FAIL", "error": "invalid fictional fixture"}))
        return 1
    print(json.dumps(result, indent=2))
    return 0 if result["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
