"""Join checked-in registry, health and coverage fixtures for a read-only view."""
from html import escape
import json
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
REGISTRY = HERE.parent / "service-registry-reconciliation"
COVERAGE = HERE.parent / "git-manager-coverage"


def fleet_rows(seed, reconcile):
    registry = seed["registry"]
    project = registry["project"]
    runtime = reconcile(registry, seed["capture"])
    now = seed["as_of"]
    limit = seed["max_age_seconds"]
    if type(now) is not int or type(limit) is not int or limit <= 0:
        raise ValueError("Expected a fixed fixture clock and a positive freshness limit.")
    evidence = {}
    for observation in seed["health_evidence"]:
        if observation["project"] != project:
            continue
        name = observation["service_id"]
        if name not in runtime["registered"] or name in evidence:
            raise ValueError("Unexpected or duplicate in-scope health evidence.")
        if type(observation["observed_at"]) is not int or type(observation["healthy"]) is not bool:
            raise ValueError("Expected a timestamp and explicit boolean health.")
        evidence[name] = observation

    rows = []
    for service, presence in runtime["registered"].items():
        observation = evidence.get(service)
        age = None if observation is None else now - observation["observed_at"]
        if presence != "RUNNING" or age is None or age < 0:
            health, age = "unavailable", None
        elif age > limit:
            health = "stale"
        else:
            health = "healthy" if observation["healthy"] else "unhealthy"
        rows.append({"service": service, "presence": presence, "health": health, "age_seconds": age})
    return rows


def load_fixture():
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    registry = runpy.run_path(str(REGISTRY / "replay.py"))["reconcile"]
    coverage = runpy.run_path(str(COVERAGE / "replay.py"))
    groups = json.loads(coverage["FIXTURE"].read_text(encoding="utf-8"))
    rows = coverage["reconcile"](groups)["projects"]
    snapshot = {
        "project": seed["registry"]["project"],
        "max_age_seconds": seed["max_age_seconds"],
        "fleet": fleet_rows(seed, registry),
        "coverage": [{"project": row["project"], "source_files": row["source_files"]} for row in rows],
    }
    return seed, registry, snapshot


def render(snapshot):
    services = []
    for row in snapshot["fleet"]:
        age = "Unavailable" if row["age_seconds"] is None else f'{row["age_seconds"]} seconds'
        health = escape(row["health"])
        services.append(
            f'<tr><th scope="row">{escape(row["service"])}</th><td>{escape(row["presence"])}</td>'
            f'<td class="health {health}">{health.title()}</td><td>{age}</td></tr>'
        )
    projects = []
    for row in snapshot["coverage"]:
        files = "Unavailable" if row["source_files"] is None else str(row["source_files"])
        projects.append(f'<tr><th scope="row">{escape(row["project"])}</th><td>{files}</td></tr>')
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fleet Inventory</title>
<style>
:root {{ color-scheme: light; font: 16px/1.55 system-ui, sans-serif; color: #192f3a; background: #eff4f2 }}
body {{ margin: 0 }} main {{ box-sizing: border-box; width: min(100%, 60rem); margin: auto; padding: clamp(1.25rem, 5vw, 3rem) }}
header {{ border-left: 4px solid #286d62; padding-left: 1.15rem; margin-bottom: 2rem }}
h1 {{ font-size: clamp(2rem, 6vw, 3rem); line-height: 1.1; margin: 0 }} p {{ color: #415864; margin: .7rem 0 }}
h2 {{ margin: 0 0 .45rem; font-size: 1.25rem }} section {{ margin: 1.4rem 0 }}
.table-scroll {{ overflow-x: auto; background: #fff; border: 1px solid #b6c9c3; border-radius: .65rem }}
table {{ border-collapse: collapse; width: 100% }} th, td {{ padding: .7rem .85rem; text-align: left; white-space: nowrap }}
thead {{ background: #e3eeea }} tbody tr + tr {{ border-top: 1px solid #dce6e2 }}
.health {{ font-weight: 650 }} .healthy {{ color: #176045 }} .stale {{ color: #804e12 }}
.unavailable, .unhealthy {{ color: #772d47 }} a {{ color: #185b53 }} a:focus-visible {{ outline: 2px solid #185b53; outline-offset: 3px }}
</style>
</head>
<body>
<main>
<header><h1>Fleet Inventory</h1>
<p>Fictional project {escape(snapshot["project"])}. Health evidence older than {snapshot["max_age_seconds"]} seconds is stale.</p>
<a href="/api/inventory">View JSON</a></header>
<section aria-labelledby="services"><h2 id="services">Service status</h2>
<div class="table-scroll"><table aria-labelledby="services">
<thead><tr><th scope="col">Service</th><th scope="col">Registry presence</th><th scope="col">Health</th><th scope="col">Evidence age</th></tr></thead>
<tbody>{''.join(services)}</tbody></table></div></section>
<section aria-labelledby="coverage"><h2 id="coverage">Git project coverage</h2>
<div class="table-scroll"><table aria-labelledby="coverage">
<thead><tr><th scope="col">Project</th><th scope="col">Source files</th></tr></thead>
<tbody>{''.join(projects)}</tbody></table></div></section>
</main>
</body>
</html>
"""
