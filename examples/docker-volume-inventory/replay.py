"""Replay Docker volume references from an invented inventory."""
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_strings(entries, label):
    require(isinstance(entries, list), f"Expected a list of {label}.")
    require(all(isinstance(entry, str) and entry.strip() for entry in entries),
            f"Invalid {label}.")
    values = set(entries)
    require(len(values) == len(entries), f"Duplicate {label}.")
    return values


def classify(inventory):
    volumes = unique_strings(inventory["volume_names"], "volume names")
    listed = unique_strings(inventory["container_ids"], "container IDs")
    inspections = inventory["inspections"]
    require(isinstance(inspections, list), "Expected a list of container inspections.")
    seen = set()
    running = set()
    stopped = set()

    for record in inspections:
        container = record["Id"]
        require(isinstance(container, str) and container in listed and container not in seen,
                "Unexpected or duplicate container inspection.")
        seen.add(container)
        is_running = record["State"]["Running"]
        require(isinstance(is_running, bool), "Expected a boolean running state.")
        mounts = record["Mounts"]
        require(isinstance(mounts, list), "Expected a list of container mounts.")
        references = running if is_running else stopped
        for mount in mounts:
            kind = mount["Type"]
            require(kind in ("volume", "bind", "tmpfs"), "Unsupported mount type.")
            if kind == "volume":
                name = mount["Name"]
                require(isinstance(name, str) and name in volumes,
                        "Container inspection references a volume missing from the inventory.")
                references.add(name)

    states = dict.fromkeys(volumes, "UNKNOWN")
    if seen == listed:
        states = dict.fromkeys(volumes, "UNREFERENCED")
        states.update(dict.fromkeys(stopped, "STOPPED_ONLY"))
    states.update(dict.fromkeys(running, "ACTIVE"))
    return states


def volumes_in_state(states, state):
    return sorted(name for name, observed in states.items() if observed == state)


def replay(seed):
    inventory = seed["inventory"]
    complete = classify(inventory)
    expected = seed["expected"]
    require(volumes_in_state(complete, "ACTIVE") == expected["active"],
            "Running references did not match the seed.")
    print("PASS active: a running mount takes precedence over a stopped reference.")

    require(volumes_in_state(complete, "STOPPED_ONLY") == expected["stopped_only"],
            "Stopped-only references did not match the seed.")
    print("PASS stopped only: a stopped container still references its volume.")

    require(volumes_in_state(complete, "UNREFERENCED") == expected["unreferenced"],
            "Unreferenced volumes did not match the complete seed.")
    inspection_to_omit = seed["omit_inspection"]
    inspections = [record for record in inventory["inspections"]
                   if record["Id"] != inspection_to_omit]
    require(len(inspections) == len(inventory["inspections"]) - 1,
            "Expected exactly one omitted container inspection.")
    incomplete = classify({**inventory, "inspections": inspections})
    require(incomplete == expected["incomplete"],
            "Incomplete inspection must preserve known active references and withhold negative conclusions.")
    print("PASS missing evidence: an unreferenced volume becomes unknown after an inspection is omitted.")


def main():
    try:
        replay(json.loads(SEED.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        raise SystemExit("Replay failed while reading the fictional inventory.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print("PASS Docker volume reference replay: 3/3 cases.")


if __name__ == "__main__":
    main()
