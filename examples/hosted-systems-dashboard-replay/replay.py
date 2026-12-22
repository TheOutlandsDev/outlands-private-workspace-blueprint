"""Verify fictional Hosted Systems readiness in disposable Grafana and Chromium."""

import argparse
import json
import os
from pathlib import Path
from runpy import run_path
import socket
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXAMPLES = HERE.parent
UID = "hosted-systems-replay"
CASES = {"ready": "Complete capture", "blocked": "Dependency down", "unknown": "Partial capture"}
EVIDENCE = {"RUNNING": "Running", "MISSING": "Not running", "UNKNOWN": "Unknown"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def evaluate(seed):
    registry = run_path(str(EXAMPLES / "service-registry-reconciliation" / "replay.py"))
    planner = run_path(str(ROOT / "tools" / "workspace-plan" / "workspace_plan.py"))
    graph = seed["graph"]
    target = seed["target"]
    require(graph.keys() == set(seed["registry"]["expected_services"]) and target in graph,
            "Graph and registry must describe the same fictional services.")
    require(all(planner["valid_id"](service) and planner["valid_list"](deps) for service, deps in graph.items()),
            "Invalid fictional dependency identifiers.")
    require(all(dep in graph for deps in graph.values() for dep in deps), "Missing catalog dependency.")
    index = {service: {"requires": deps} for service, deps in graph.items()}
    planner["order_systems"](index, list(index))
    dependencies = planner["order_systems"](index, [target])
    require(seed["cases"].keys() == CASES.keys(), "Expected three seeded captures.")
    reports = {}
    for case in CASES:
        fixture = seed["cases"][case]
        capture = registry["reconcile"](seed["registry"], fixture["capture"])
        statuses = {service: capture["registered"][service] for service in dependencies}
        missing = [service for service, status in statuses.items() if status == "MISSING"]
        unknown = [service for service, status in statuses.items() if status == "UNKNOWN"]
        if missing:
            state, affected = "Blocked", missing
        elif unknown:
            state, affected = "Unknown", unknown
        else:
            state, affected = "Ready", []
        report = {"state": state, "affected": affected, "evidence": statuses}
        require(report == fixture["expected"], f"The {case} capture differs from its expected readiness.")
        reports[case] = report
    return reports


def panel_markdown(target, report):
    state = report["state"]
    names = ", ".join(report["affected"])
    if state == "Blocked":
        reason = f"Confirmed not running: {names}."
    elif state == "Unknown":
        reason = f"No in-project evidence: {names}."
    else:
        reason = "All required services are confirmed running."
    rows = "\n".join(f"| {service} | {EVIDENCE[status]} |" for service, status in report["evidence"].items())
    return f"## {state}\n\nTarget: **{target}**\n\n{reason}\n\n| Service | Runtime evidence |\n| --- | --- |\n{rows}"


def provision(lab, target, reports):
    provider_dir = lab / "provisioning" / "dashboards"
    dashboard_dir = lab / "dashboard-files"
    provider_dir.mkdir(parents=True)
    dashboard_dir.mkdir()
    provider = {"apiVersion": 1, "providers": [{
        "name": "hosted-systems", "type": "file", "allowUiUpdates": False,
        "options": {"path": str(dashboard_dir)},
    }]}
    (provider_dir / "hosted-systems.yaml").write_text(json.dumps(provider), encoding="utf-8")
    panels = [
        {"id": index + 1, "title": CASES[case], "type": "text",
         "gridPos": {"h": 12, "w": 8, "x": index * 8, "y": 0},
         "options": {"mode": "markdown", "content": panel_markdown(target, report)}}
        for index, (case, report) in enumerate(reports.items())
    ]
    dashboard = {"uid": UID, "title": "Hosted Systems", "editable": False,
                 "schemaVersion": 39, "version": 1, "panels": panels}
    (dashboard_dir / "hosted-systems.json").write_text(json.dumps(dashboard), encoding="utf-8")
    return dashboard


def run(home, lab, seed, reports):
    tools = run_path(str(EXAMPLES / "grafana-dashboard-provisioning-rollback" / "replay.py"))
    expected = provision(lab, seed["target"], reports)
    with tools["grafana"](home, lab) as (port, auth):
        status, data = tools["request"](port, "GET", f"/api/dashboards/uid/{UID}", auth)
        tools["require_ok"](status, "Hosted Systems dashboard readback")
        dashboard = json.loads(data)["dashboard"]
        require(dashboard["uid"] == UID and dashboard["title"] == expected["title"] and not dashboard["editable"],
                "Grafana did not load the read-only dashboard.")
        require([p["options"] for p in dashboard["panels"]] == [p["options"] for p in expected["panels"]],
                "Grafana did not load the expected readiness panels.")
        # Keep the Chromium profile and singleton socket under a short path.
        with TemporaryDirectory(prefix="hosted-chrome-", dir="/tmp") as browser_tmp:
            run = subprocess.run(
                ["node", HERE / "browser_check.cjs"], input=json.dumps({"port": port, "auth": auth}),
                capture_output=True, text=True, timeout=75, env={**os.environ, "TMPDIR": browser_tmp},
            )
            require(run.returncode == 0, "Chromium did not verify the three readiness panels.")
            browser = json.loads(run.stdout)
        require(not Path(browser_tmp).exists(), "Disposable Chromium state remained on disk.")
        require(browser["result"] == "PASS" and browser["external_requests"] == 0,
                "Chromium did not report a passing offline replay.")
    with socket.socket() as probe:
        probe.settimeout(1)
        require(probe.connect_ex(("127.0.0.1", port)) != 0, "Disposable Grafana listener remained open.")
    return browser


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grafana-dir", required=True, type=Path)
    args = parser.parse_args()
    if ({name for _, name in socket.if_nameindex()} != {"lo"}
            or Path("/proc/net/route").read_text().splitlines()[1:]):
        parser.error("Run in a Linux network namespace with only loopback and no routes.")
    home = args.grafana_dir.resolve(strict=True)
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    reports = evaluate(seed)
    with TemporaryDirectory(prefix="hosted-systems-") as directory:
        lab = Path(directory)
        browser = run(home, lab, seed, reports)
    require(not lab.exists(), "Disposable Grafana state remained on disk.")
    print(json.dumps({"result": "PASS", "cases": reports, "browser": browser,
                      "listeners_closed": True, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
