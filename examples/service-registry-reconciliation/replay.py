"""Compare a fictional service registry with scoped runtime captures."""
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
CASES = {
    "match": "both registered services were observed running in their project",
    "drift": "reported one missing and one unregistered running service in scope",
    "partial": "kept the confirmed match and marked the unseen service unknown",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identifier(value):
    require(isinstance(value, str) and bool(value) and value == value.strip(),
            "Expected a nonempty project or service identifier.")
    return value


def reconcile(registry, capture):
    project = identifier(registry["project"])
    require(identifier(capture["scope"]) == project, "Runtime capture scope differs from registry.")
    complete = capture["complete"]
    require(isinstance(complete, bool), "Runtime capture needs an explicit boolean completeness value.")

    service_ids = registry["expected_services"]
    require(isinstance(service_ids, list), "Expected a list of registered service IDs.")
    registered = {identifier(service_id) for service_id in service_ids}
    require(len(registered) == len(service_ids), "Duplicate registered service IDs.")

    observations = capture["running_services"]
    require(isinstance(observations, list), "Expected a list of running service observations.")
    running = set()
    for row in observations:
        observed_project = identifier(row["project"])
        service_id = identifier(row["service_id"])
        if observed_project == project:
            require(service_id not in running, "Duplicate running service observation in scope.")
            running.add(service_id)

    unseen_status = "MISSING" if complete else "UNKNOWN"
    return {
        "registered": {
            service_id: "RUNNING" if service_id in running else unseen_status
            for service_id in sorted(registered)
        },
        "unregistered_running": sorted(running - registered),
    }


def replay(seed):
    cases = seed["cases"]
    require(isinstance(cases, dict) and cases.keys() == CASES.keys(),
            "Expected the match, drift, and partial cases in the seed.")
    for name, description in CASES.items():
        case = cases[name]
        report = reconcile(seed["registry"], case["capture"])
        require(report == case["expected"], f"The {name} report differs from the seeded expectation.")
        print(f"PASS {name}: {description}.")


def main():
    try:
        replay(json.loads(SEED.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        raise SystemExit("Replay failed while reading the fictional registry or capture.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print("PASS service registry reconciliation: 3/3 cases.")


if __name__ == "__main__":
    main()
