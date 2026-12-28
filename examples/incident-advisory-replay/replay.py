"""Review fictional witness and heartbeat evidence on a fixed clock."""

import argparse
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
POLL_INTERVAL = 10
FRESHNESS_LIMIT = 15
CONFIRMATION_WINDOW = 30
REQUIRED_MISSES = 3


def report(decision, reason, misses=0, expires_at=None):
    return {
        "decision": decision,
        "reason": reason,
        "consecutive_misses": misses,
        "recommendation": "inspect_console" if decision == "advisory" else None,
        "expires_at": expires_at,
    }


def valid_observation(value, result_key):
    return (
        isinstance(value, dict)
        and all(isinstance(value.get(key), str) and value[key].strip() for key in ("source", "path"))
        and type(value.get("observed_at")) is int
        and value["observed_at"] >= 0
        and type(value.get("path_healthy")) is bool
        and type(value.get(result_key)) is bool
    )


def assess_poll(poll):
    witnesses, heartbeat = poll.get("witnesses"), poll.get("heartbeat")
    if not isinstance(witnesses, list) or len(witnesses) != 2 or heartbeat is None:
        return "evidence_missing", None
    if not all(valid_observation(witness, "reachable") for witness in witnesses) or not valid_observation(
        heartbeat, "received"
    ):
        return "evidence_unverified", None

    observations = [*witnesses, heartbeat]
    if any(value["observed_at"] != poll["at"] for value in observations):
        return "evidence_not_aligned", None
    if any(len({value[key] for value in observations}) != len(observations) for key in ("source", "path")):
        return "independence_unverified", None
    if not all(value["path_healthy"] for value in observations):
        return "network_unverified", None
    if any(witness["reachable"] for witness in witnesses):
        return "target_observed_reachable", None
    if heartbeat["received"]:
        return "heartbeat_received", None

    witness_paths = tuple(sorted((value["source"], value["path"]) for value in witnesses))
    return "miss", (witness_paths, (heartbeat["source"], heartbeat["path"]))


def evaluate(polls, evaluated_at):
    if type(evaluated_at) is not int or evaluated_at < 0:
        return report("unknown", "clock_unverified")
    if not polls:
        return report("unknown", "evidence_missing")
    if any(not isinstance(poll, dict) or type(poll.get("at")) is not int or poll["at"] < 0 for poll in polls):
        return report("unknown", "poll_time_unverified")

    times = [poll["at"] for poll in polls]
    if any(previous >= current for previous, current in zip(times, times[1:])):
        return report("unknown", "poll_order_unverified")
    if not 0 <= evaluated_at - times[-1] < FRESHNESS_LIMIT:
        return report("unknown", "latest_poll_stale_or_future")

    latest, sources = assess_poll(polls[-1])
    if latest in ("target_observed_reachable", "heartbeat_received"):
        return report("no_action", latest)
    if latest != "miss":
        return report("unknown", latest)

    earliest = times[-1]
    misses = 1
    for earlier in reversed(polls[-REQUIRED_MISSES:-1]):
        if earliest - earlier["at"] != POLL_INTERVAL or assess_poll(earlier) != ("miss", sources):
            break
        earliest = earlier["at"]
        misses += 1
    if misses < REQUIRED_MISSES:
        return report("wait", "more_confirmations_needed", misses)

    expiry = min(times[-1] + FRESHNESS_LIMIT, earliest + CONFIRMATION_WINDOW)
    if evaluated_at >= expiry:
        return report("unknown", "confirmation_expired", misses)
    return report("advisory", "independent_consecutive_misses", misses, expiry)


def replay(seed):
    if seed.get("fictional") is not True or not seed.get("cases"):
        raise ValueError("Expected a fictional fixture with cases.")
    results = []
    case_ids = set()
    for case in seed["cases"]:
        case_id = case["id"]
        if not isinstance(case_id, str) or not case_id or case_id in case_ids:
            raise ValueError("Expected unique case IDs.")
        case_ids.add(case_id)
        polls = [seed["polls"][name] for name in case["polls"]]
        actual = evaluate(polls, case["evaluated_at"])
        if actual != case["expected"]:
            raise ValueError(f"{case_id} did not match its expected outcome.")
        results.append({"case": case_id, **actual})
    return results


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        results = replay(json.loads(SEED.read_text(encoding="utf-8")))
    except (OSError, KeyError, AttributeError, TypeError, ValueError) as error:
        raise SystemExit(f"Incident Advisory replay failed: {error}") from None
    print(json.dumps({"result": "PASS", "fictional_fixture": True, "cases": results}, indent=2))


if __name__ == "__main__":
    main()
