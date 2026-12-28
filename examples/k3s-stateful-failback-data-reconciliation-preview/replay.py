"""Compare fictional journals before returning a stateful writer to service."""

import hashlib
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "journals_match_through_acknowledged_update": ("pass", "journals_match", None),
    "returning_journal_is_missing_update": ("hold", "returning_journal_needs_resync", 43),
    "same_sequence_has_different_contents": ("blocked", "journal_contents_diverge", 43),
}


def capture_matches(plan, role, capture, now):
    if not isinstance(capture, dict) or capture.get("complete") is not True:
        return False
    observed_at = capture.get("observed_at")
    return (
        type(observed_at) is int
        and plan["review_start"] <= observed_at <= now
        and now - observed_at <= plan["max_age_seconds"]
        and capture.get("replica") == plan["replicas"][role]
        and all(capture.get(key) == plan[key] for key in ("observer", "review", "workload", "lineage"))
    )


def complete_journal(capture, anchor):
    entries = capture.get("entries")
    if not isinstance(entries, list) or not entries or entries[0] != anchor:
        return False
    return all(
        isinstance(entry, dict)
        and set(entry) == {"sequence", "value"}
        and type(entry["sequence"]) is int
        and entry["sequence"] == sequence
        and isinstance(entry["value"], str)
        and bool(entry["value"])
        for sequence, entry in enumerate(entries, anchor["sequence"])
    )


def preview(plan, captures, now):
    for role in ("active", "returning"):
        if not capture_matches(plan, role, captures.get(role), now):
            return "hold", f"{role}_capture_unverified", None

    returning_capture = captures["returning"]
    if returning_capture.get("write_fenced") is not True:
        return "hold", "returning_write_fence_unverified", None
    if not complete_journal(captures["active"], plan["anchor"]):
        return "hold", "active_journal_unverified", None
    if not complete_journal(returning_capture, plan["anchor"]):
        return "hold", "returning_journal_unverified", None

    active = captures["active"]["entries"]
    returning = returning_capture["entries"]
    if active[-1]["sequence"] != plan["acknowledged_through"]:
        return "hold", "acknowledged_boundary_unverified", None

    for expected, actual in zip(active, returning):
        if expected != actual:
            return "blocked", "journal_contents_diverge", expected["sequence"]
    if len(returning) > len(active):
        return "blocked", "returning_journal_has_extra_entries", returning[len(active)]["sequence"]
    if len(returning) < len(active):
        return "hold", "returning_journal_needs_resync", active[len(returning)]["sequence"]
    return "pass", "journals_match", None


def main():
    original = SEED.read_bytes()
    fixture_hash = hashlib.sha256(original).hexdigest()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], case["captures"], seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    if hashlib.sha256(SEED.read_bytes()).hexdigest() != fixture_hash:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason, "issue_sequence": sequence}
            for name, (decision, reason, sequence) in outcomes.items()
        ],
        "fixture_sha256": fixture_hash,
        "fixture_hash_unchanged": True,
        "live_restores": 0,
        "storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
