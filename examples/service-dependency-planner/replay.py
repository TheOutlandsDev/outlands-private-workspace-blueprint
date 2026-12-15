"""Verify startup order and refusal diagnostics for fictional service graphs."""
import argparse
import json
from pathlib import Path
import runpy
import sys


HERE = Path(__file__).resolve().parent
PLANNER = HERE.parents[1] / "tools" / "workspace-plan" / "workspace_plan.py"
CASES = ("valid_graph", "missing_prerequisite", "circular_dependency")


def evaluate(graph, planner):
    data = {
        "schema_version": 1,
        "synthetic_fixture": True,
        "systems": [
            {"id": service, "requires": prerequisites, "coverage": "REHEARSAL"}
            for service, prerequisites in graph.items()
        ],
        "profiles": {profile: list(graph) for profile in planner["PROFILES"]},
    }
    try:
        plan = planner["make_plan"](data)
    except planner["MissingDependency"] as error:
        return {
            "decision": "blocked",
            "startup_order": [],
            "reason": "missing_prerequisite",
            "blocked_service": error.system,
            "missing_service": error.dependency,
        }
    except planner["DependencyCycle"] as error:
        return {
            "decision": "blocked",
            "startup_order": [],
            "reason": "circular_dependency",
            "cycle": error.path,
        }
    return {
        "decision": "ordered",
        "startup_order": [step["system"] for step in plan["steps"]],
    }


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        planner = runpy.run_path(str(PLANNER))
        seed = json.loads(
            (HERE / "seed.json").read_text(encoding="utf-8"),
            object_pairs_hook=planner["unique_object"],
        )
        if seed.keys() != set(CASES):
            raise ValueError("The fixture must contain the three named cases.")
        results = {}
        for name in CASES:
            case = seed[name]
            report = evaluate(case["graph"], planner)
            if report != case["expected"]:
                raise ValueError(f"{name}: the result differs from the seeded expectation.")
            results[name] = report
    except (OSError, AttributeError, KeyError, TypeError, ValueError, RecursionError) as error:
        print(f"Service Dependency Planner replay failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"result": "PASS", "cases": results, "deployment_authorized": False}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
