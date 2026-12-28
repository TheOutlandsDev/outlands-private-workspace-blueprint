"""Compare captured fictional ingress route and backend Service evidence."""

import hashlib
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
EXPECTED = {
    "route_and_response_match": ("pass", "route_and_response_match_expected_service"),
    "route_targets_wrong_service": ("blocked", "route_target_differs_from_expected_service"),
    "route_capture_predates_cutover": ("hold", "route_observation_predates_cutover"),
}


def observation_issue(observation, plan, now):
    if not isinstance(observation, dict) or observation.get("observer") != plan["observer"]:
        return "observation_identity_unverified"
    observed_at = observation.get("observed_at")
    if type(observed_at) is not int:
        return "observation_time_unverified"
    if observed_at < plan["cutover_at"]:
        return "observation_predates_cutover"
    if not 0 <= now - observed_at <= plan["max_age_seconds"]:
        return "observation_outside_freshness_window"
    return None


def valid_target(target):
    if not isinstance(target, dict) or target.keys() != {"namespace", "name", "port"}:
        return False
    return (
        all(isinstance(target[key], str) and target[key] for key in ("namespace", "name"))
        and type(target["port"]) is int
        and 1 <= target["port"] <= 65535
    )


def matches_workload(response, plan):
    return isinstance(response, dict) and response == {
        "http_status": 200,
        "workload": plan["workload"],
    }


def preview(plan, case, now):
    route = case.get("route")
    service = case.get("service")
    for source, observation in (("route", route), ("service", service)):
        issue = observation_issue(observation, plan, now)
        if issue:
            return "hold", f"{source}_{issue}"
    if abs(route["observed_at"] - service["observed_at"]) > plan["max_pair_skew_seconds"]:
        return "hold", "route_and_service_observations_not_comparable_in_time"
    if route.get("request") != plan["request"] or route.get("route_id") != plan["route_id"]:
        return "hold", "route_identity_unverified"
    if service.get("target") != plan["service"] or not matches_workload(service.get("response"), plan):
        return "hold", "expected_service_response_unverified"
    target = route.get("target")
    if not valid_target(target):
        return "hold", "route_target_unverified"
    if target != plan["service"]:
        return "blocked", "route_target_differs_from_expected_service"
    if not matches_workload(route.get("response"), plan):
        return "hold", "route_response_unverified"
    return "pass", "route_and_response_match_expected_service"


def main():
    original = SEED.read_bytes()
    fixture_hash = hashlib.sha256(original).hexdigest()
    seed = json.loads(original.decode("utf-8"))
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        outcomes[name] = preview(seed["plan"], case, seed["now"])
    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded decisions: {outcomes}")

    if hashlib.sha256(SEED.read_bytes()).hexdigest() != fixture_hash:
        raise SystemExit("Fixture bytes changed during replay")
    print(json.dumps({
        "result": "PASS",
        "clock": seed["now"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason}
            for name, (decision, reason) in outcomes.items()
        ],
        "fixture_sha256": fixture_hash,
        "fixture_hash_unchanged": True,
        "live_requests_performed": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
