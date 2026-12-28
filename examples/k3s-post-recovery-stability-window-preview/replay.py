"""Review a fixed post-recovery window using fictional observations."""

from hashlib import sha256
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
SCOPE = ("recovery", "controller", "workload", "lineage", "writer", "former_writer")
EXPECTED = {
    "complete_stable_window": ("pass", "window_ready_for_review", None, []),
    "missing_middle_observation": ("hold", "missing_window_observations", None, [260]),
    "former_writer_accepted_write": ("blocked", "former_writer_accepted_write", 260, []),
}


def assess(plan, observations):
    start = plan["window_start"]
    duration = plan["window_duration"]
    interval = plan["sample_interval"]
    end = start + duration
    if interval <= 0 or duration <= 0 or duration % interval:
        raise SystemExit("The window must contain whole positive sampling intervals")
    if plan["reviewed_at"] < end:
        return "hold", "window_still_open", None, []

    required = set(range(start, end + 1, interval))
    checkpoints = {}
    duplicate_ticks = set()
    for sample in observations:
        tick = sample.get("observed_at")
        if type(tick) is not int or not start <= tick <= end:
            continue
        if any(sample.get(key) != plan[key] for key in SCOPE):
            continue

        former_writes = sample.get("former_writes_in_window")
        if type(former_writes) is int and former_writes > 0:
            return "blocked", "former_writer_accepted_write", tick, []
        if sample.get("former_fenced") is False:
            return "blocked", "former_writer_fence_lost", tick, []

        checkpoint = sample.get("readback_checkpoint")
        if type(checkpoint) is int and checkpoint < plan["accepted_checkpoint"]:
            return "blocked", "accepted_checkpoint_missing", tick, []
        if (sample.get("former_fenced") is not True or type(former_writes) is not int
                or former_writes != 0 or type(checkpoint) is not int):
            continue
        if tick in checkpoints:
            duplicate_ticks.add(tick)
        checkpoints[tick] = checkpoint

    missing = sorted(required - checkpoints.keys())
    if missing:
        return "hold", "missing_window_observations", None, missing
    if duplicate_ticks:
        return "hold", "duplicate_window_observations", min(duplicate_ticks), []

    previous = plan["accepted_checkpoint"]
    for tick, checkpoint in sorted(checkpoints.items()):
        if checkpoint < previous:
            return "blocked", "checkpoint_regressed", tick, []
        previous = checkpoint
    return "pass", "window_ready_for_review", None, []


def main():
    original = SEED.read_bytes()
    seed = json.loads(original)
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        observations = [
            seed["observations"][key] for key in case["observations"]
        ]
        outcomes[name] = assess(seed["plan"], observations)

    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded stability outcomes: {outcomes}")
    if SEED.read_bytes() != original:
        raise SystemExit("Fixture bytes changed during replay")

    print(json.dumps({
        "result": "PASS",
        "reviewed_at": seed["plan"]["reviewed_at"],
        "cases": [
            {
                "case": name,
                "decision": decision,
                "reason": reason,
                "issue_tick": tick,
                "missing_observation_ticks": missing,
            }
            for name, (decision, reason, tick, missing) in outcomes.items()
        ],
        "fixture_sha256": sha256(original).hexdigest(),
        "fixture_hash_unchanged": True,
        "live_probes": 0,
        "notifications_sent": 0,
        "incident_changes": 0,
        "live_storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
