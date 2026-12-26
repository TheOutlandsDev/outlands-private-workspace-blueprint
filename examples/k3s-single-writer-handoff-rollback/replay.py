#!/usr/bin/env python3
"""Replay advisory K3s single-writer handoff and rollback decisions."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


FIXTURE = Path(__file__).with_name("seed.json")
CASE_STEPS = {
    "ready_for_cutover": ("source_isolated",),
    "source_still_writing": ("source_active",),
    "destination_failed_after_cutover": (
        "destination_active", "older_source_checkpoint", "rollback_evidence_complete",
    ),
}


def assess(handoff, checkpoint, phase, evidence, receipt):
    if phase == "cutover":
        outgoing, incoming = "source", "destination"
    elif phase == "rollback":
        outgoing, incoming = "destination", "source"
    else:
        raise ValueError("Expected cutover or rollback.")

    previous = evidence[outgoing]
    candidate = evidence[incoming]
    expected_receipt = {
        "handoff": handoff["id"],
        "volume": handoff["volume"],
        "node": handoff[incoming],
        "checkpoint": checkpoint["id"],
        "sha256": checkpoint["sha256"],
    }
    if previous.get("running") is not False or previous.get("fence_confirmed") is not True:
        decision = "blocked" if phase == "cutover" else "hold"
        reason = "outgoing_writer_not_isolated"
    elif candidate.get("running") is not False:
        decision, reason = "blocked", "incoming_writer_not_stopped"
    elif phase == "cutover" and evidence.get("destination_placement_eligible") is not True:
        decision, reason = "hold", "destination_placement_unverified"
    elif phase == "rollback" and evidence.get("destination_check") != "failed":
        decision, reason = "hold", "destination_failure_unverified"
    elif receipt != expected_receipt:
        decision, reason = "hold", "incoming_checkpoint_unverified"
    else:
        decision, reason = "ready_for_review", f"{phase}_evidence_matches"

    return {
        "phase": phase,
        "outgoing_writer": handoff[outgoing],
        "incoming_writer": handoff[incoming],
        "expected_checkpoint": checkpoint["id"],
        "decision": decision,
        "reason": reason,
    }


def replay(seed):
    handoff = seed["handoff"]
    if handoff["source"] == handoff["destination"]:
        raise ValueError("A handoff needs distinct source and destination workers.")
    checkpoint = seed["checkpoint"]
    if sha256(checkpoint["contents"].encode("utf-8")).hexdigest() != checkpoint["sha256"]:
        raise ValueError("The seeded checkpoint bytes differ from the expected SHA-256.")
    if tuple(case["id"] for case in seed["cases"]) != tuple(CASE_STEPS):
        raise ValueError("Expected the three seeded handoff cases in order.")

    results = []
    for case in seed["cases"]:
        if tuple(step["id"] for step in case["steps"]) != CASE_STEPS[case["id"]]:
            raise ValueError(f"Unexpected evidence sequence for {case['id']}.")
        steps = []
        for step in case["steps"]:
            receipt = seed["receipts"].get(step.get("receipt"))
            report = assess(handoff, checkpoint, case["phase"], step, receipt)
            actual = {field: report[field] for field in ("decision", "reason")}
            if actual != step["expected"]:
                raise ValueError(f"Unexpected decision for {case['id']}/{step['id']}.")
            steps.append({"id": step["id"], **report})
        results.append({"id": case["id"], "steps": steps})
    return results


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        original = FIXTURE.read_bytes()
        fixture_sha256 = sha256(original).hexdigest()
        cases = replay(json.loads(original))
        if sha256(FIXTURE.read_bytes()).hexdigest() != fixture_sha256:
            raise ValueError("The fixture SHA-256 changed during replay.")
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"K3s handoff replay failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"result": "PASS", "mode": "advisory", "cluster_writes": 0,
                      "cutover_performed": False, "rollback_performed": False,
                      "fixture_sha256": fixture_sha256, "fixture_hash_unchanged": True,
                      "cases": cases}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
