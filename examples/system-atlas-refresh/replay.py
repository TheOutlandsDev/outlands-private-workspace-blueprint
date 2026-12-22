#!/usr/bin/env python3
"""Replay atomic publication of a fictional System Atlas snapshot."""

import argparse
from fcntl import LOCK_EX, flock
from hashlib import sha256
import json
import os
from pathlib import Path
from runpy import run_path
from tempfile import NamedTemporaryFile, TemporaryDirectory

HERE = Path(__file__).resolve().parent
SNAPSHOT = "current.json"
REQUIRED_SOURCES = {"runtime", "dependencies"}


def positive_generation(value):
    if type(value) is not int or value < 1:
        raise ValueError("Snapshot generations must be positive integers.")
    return value


def source_inputs(capture):
    missing = sorted(REQUIRED_SOURCES - capture.keys())
    if capture.keys() - REQUIRED_SOURCES:
        raise ValueError("Unexpected fictional collector source.")
    incomplete = []
    if "runtime" in capture:
        complete = capture["runtime"]["complete"]
        if type(complete) is not bool:
            raise ValueError("Runtime completeness must be a boolean.")
        if not complete:
            incomplete.append("runtime")
    return missing, incomplete


def project_snapshot(registry, sources, generation):
    reconcile = run_path(str(HERE.parent / "service-registry-reconciliation" / "replay.py"))["reconcile"]
    dependencies = run_path(str(HERE.parent / "service-dependency-planner" / "replay.py"))
    planner = run_path(str(dependencies["PLANNER"]))
    report = reconcile(registry, sources["runtime"])
    graph = sources["dependencies"]
    if graph.keys() != report["registered"].keys():
        raise ValueError("Dependency records must cover exactly the registered services.")
    plan = dependencies["evaluate"](graph, planner)
    if plan["decision"] != "ordered":
        raise ValueError("The fictional dependency graph could not be ordered.")
    return {
        "project": registry["project"],
        "generation": generation,
        "services": report["registered"],
        "unregistered_running": report["unregistered_running"],
        "dependencies": graph,
        "startup_order": plan["startup_order"],
    }


def publish(path, snapshot):
    payload = json.dumps(snapshot, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    with NamedTemporaryFile(dir=path.parent, prefix=".atlas-", suffix=".tmp", delete=False) as file:
        staged = Path(file.name)
        try:
            file.write(payload)
            file.flush()
            os.fsync(file.fileno())
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def refresh(directory, registry, capture):
    generation = positive_generation(capture["generation"])
    sources = capture["sources"]
    missing, incomplete = source_inputs(sources)
    candidate = None if missing or incomplete else project_snapshot(registry, sources, generation)
    destination = directory / SNAPSHOT
    # Serialize the generation comparison and rename. Readers open the JSON without a lock.
    with (directory / ".refresh.lock").open("a", encoding="utf-8") as lock:
        flock(lock.fileno(), LOCK_EX)
        current = json.loads(destination.read_bytes()) if destination.exists() else None
        previous = None
        if current is not None:
            if current["project"] != registry["project"]:
                raise ValueError("Published snapshot belongs to a different project.")
            previous = positive_generation(current["generation"])
        report = {"capture_generation": generation, "published_generation": previous}
        if candidate is None:
            return dict(report, decision="held", reason="incomplete_capture",
                        missing_sources=missing, incomplete_sources=incomplete)
        if previous is not None and generation <= previous:
            return dict(report, decision="held", reason="generation_not_newer")
        publish(destination, candidate)
        return dict(report, decision="published", published_generation=generation)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def replay(seed, directory):
    registry = seed["registry"]
    captures = seed["cases"]
    snapshot = directory / SNAPSHOT
    initialized = refresh(directory, registry, seed["baseline"])
    require(initialized["decision"] == "published", "The baseline snapshot did not publish.")
    baseline = snapshot.read_bytes()
    require(json.loads(baseline)["generation"] == 40, "Unexpected baseline generation.")

    with snapshot.open("rb") as previous_reader:
        complete = refresh(directory, registry, captures["complete"])
        published = snapshot.read_bytes()
        require(previous_reader.read() == baseline, "Replacing the snapshot changed an existing reader's bytes.")
    require(complete == {"decision": "published", "capture_generation": 42, "published_generation": 42}
            and json.loads(published) == seed["expected_snapshot"] and published != baseline,
            "The complete capture did not replace the reader snapshot.")
    complete = dict(complete, previous_reader_unchanged=True)

    partial = refresh(directory, registry, captures["partial"])
    require(partial == {"decision": "held", "reason": "incomplete_capture", "capture_generation": 43,
                        "published_generation": 42, "missing_sources": ["dependencies"], "incomplete_sources": []}
            and snapshot.read_bytes() == published, "The partial capture changed the published snapshot or diagnostic.")
    late = refresh(directory, registry, captures["late"])
    require(late == {"decision": "held", "reason": "generation_not_newer", "capture_generation": 41,
                     "published_generation": 42} and snapshot.read_bytes() == published,
            "The late capture changed the published snapshot or diagnostic.")
    require({path.name for path in directory.iterdir()} == {SNAPSHOT, ".refresh.lock"},
            "Unexpected files remained after staging.")
    return {"cases": {"complete": complete, "partial": dict(partial, snapshot_unchanged=True),
                      "late": dict(late, snapshot_unchanged=True)}, "published_sha256": sha256(published).hexdigest()}


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="system-atlas-refresh-") as directory:
        scratch = Path(directory)
        result = replay(seed, scratch)
    require(not scratch.exists(), "The disposable snapshot directory was not removed.")
    print(json.dumps({"result": "PASS", **result, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
