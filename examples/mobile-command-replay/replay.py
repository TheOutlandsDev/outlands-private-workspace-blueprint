"""Run the fictional Mobile Command Chromium replay in disposable Grafana."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import runpy
import secrets
import socket
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
NODE = HERE.parent / "node-command-replay"
OVERVIEW = "/d/mobile-command-overview/mobile-command"
DETAIL = "/d/mobile-command-node/node-detail"


def variable(name, workers):
    options = [
        {"text": worker["label"], "value": worker["scenario"], "selected": index == 0}
        for index, worker in enumerate(workers)
    ]
    return {
        "name": name, "type": "custom", "hide": 2,
        "query": ",".join(f"{item['text']} : {item['value']}" for item in options),
        "current": options[0], "options": options,
    }


def text_panel(title, content, height):
    return {
        "id": 4, "title": title, "type": "text",
        "gridPos": {"h": height, "w": 24, "x": 0, "y": 0},
        "options": {"mode": "markdown", "content": content},
    }


def provision(lab, port, node, workers):
    node["provision"](lab, port)
    dashboards = lab / "dashboard-files"
    detail_file = dashboards / "dashboard.json"
    detail = node["read"](detail_file)
    detail.update(uid="mobile-command-node", title="Node detail",
                  templating={"list": [variable("scenario", workers)]})
    for panel in detail["panels"]:
        panel["gridPos"]["y"] += 5
    detail["panels"].insert(0, text_panel(
        "Selected worker",
        "**" + "$" + "{scenario:text}**\n\n"
        + f"[Back to Mobile Command]({OVERVIEW}?var-worker=$scenario&kiosk)",
        5,
    ))
    node["write"](detail_file, detail)
    links = "\n".join(
        f"- [{worker['label']}]({DETAIL}?var-scenario={worker['scenario']}&kiosk) — {worker['summary']}"
        for worker in workers
    )
    node["write"](dashboards / "overview.json", {
        "uid": "mobile-command-overview", "title": "Mobile Command", "schemaVersion": 39,
        "editable": False, "version": 1,
        "templating": {"list": [variable("worker", workers)]},
        "panels": [text_panel("Worker summary", "Selected worker: **" + "$" + "{worker:text}**\n\n" + links, 9)],
    })


def create_viewer(port, admin, request, require):
    user = "mobile-viewer"
    password = secrets.token_urlsafe(24)
    status, body = request(port, "POST", "/api/admin/users", admin, {
        "name": "Fictional mobile viewer", "email": "mobile-viewer@example.invalid",
        "login": user, "password": password, "OrgId": 1,
    })
    require(status == 200, "Could not create the disposable Grafana viewer.")
    user_id = json.loads(body)["id"]
    status, _ = request(port, "PATCH", f"/api/org/users/{user_id}", admin, {"role": "Viewer"})
    require(status == 200, "Could not assign the disposable Viewer role.")
    return {"port": port, "user": user, "password": password}


def run(args, lab):
    node = runpy.run_path(str(NODE / "replay.py"))
    prometheus = runpy.run_path(str(HERE.parent / "cadvisor-scrape-privacy" / "replay.py"))
    grafana = runpy.run_path(str(HERE.parent / "grafana-dashboard-provisioning-rollback" / "replay.py"))
    require = node["require"]
    workers = node["read"](HERE / "seed.json")["workers"]
    readings = node["read"](NODE / "seed.json")
    with ExitStack() as stack:
        sources = {}
        for case, metrics in readings.items():
            body = "".join(f"{node['METRIC_PREFIX']}{metric} {value}\n" for metric, value in metrics.items())
            sources[case] = stack.enter_context(prometheus["fixture_endpoint"](body.encode("utf-8")))
        metrics_port = stack.enter_context(
            node["start_prometheus"](args.prometheus, lab, sources, prometheus["vector"])
        )
        provision(lab, metrics_port, node, workers)
        port, admin = stack.enter_context(grafana["grafana"](args.grafana_dir, lab))
        viewer = create_viewer(port, admin, grafana["request"], require)
        check = subprocess.run(
            ["node", HERE / "browser_check.cjs"], input=json.dumps(viewer),
            capture_output=True, text=True, timeout=95,
        )
        require(check.returncode == 0, "Chromium verification failed: " + check.stderr.strip())
        receipt = json.loads(check.stdout)
        require(receipt["result"] == "PASS", "Chromium did not report a passing replay.")
    for listener in (*sources.values(), metrics_port, port):
        with socket.socket() as probe:
            probe.settimeout(1)
            require(probe.connect_ex(("127.0.0.1", listener)) != 0, "A replay listener remained open.")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prometheus", type=Path, required=True)
    parser.add_argument("--grafana-dir", type=Path, required=True)
    args = parser.parse_args()
    if ({name for _, name in socket.if_nameindex()} != {"lo"}
            or Path("/proc/net/route").read_text().splitlines()[1:]):
        parser.error("Run in a Linux network namespace with only loopback and no routes.")
    try:
        args.prometheus = args.prometheus.resolve(strict=True)
        args.grafana_dir = args.grafana_dir.resolve(strict=True)
        with TemporaryDirectory(prefix="mobile-command-") as directory:
            browser = run(args, Path(directory))
        if Path(directory).exists():
            raise RuntimeError("Temporary replay state remained on disk.")
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        raise SystemExit("Could not run the disposable Mobile Command replay.") from None
    print(json.dumps({"result": "PASS", "browser": browser,
                      "listeners_closed": True, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
