"""Verify fictional Grafana dashboard provisioning and exact-file rollback."""

import argparse
import base64
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep, time
from urllib.parse import parse_qs, urlsplit


HERE = Path(__file__).resolve().parent
ADMIN = "replay-admin"
DATASOURCE = {"type": "prometheus", "uid": "quartz-pier-metrics"}
RELOAD = "/api/admin/provisioning/dashboards/reload"


@contextmanager
def metric_fixture(samples):
    class MetricHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path)
            queries = parse_qs(path.query).get("query", [])
            if path.path != "/api/v1/query" or len(queries) != 1 or queries[0] not in samples:
                self.send_error(404)
                return
            metric = queries[0]
            data = {"resultType": "vector", "result": [
                {"metric": {"__name__": metric}, "value": [time(), str(samples[metric])]},
            ]}
            body = json.dumps({"status": "success", "data": data}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), MetricHandler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def request(port, method, path, auth="", payload=None):
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = f"Basic {auth}"
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request(method, path, body=data, headers=headers)
        with connection.getresponse() as response:
            return response.status, response.read(256_000)
    finally:
        connection.close()


def require_ok(status, operation):
    if status != 200:
        raise RuntimeError(f"{operation} returned HTTP {status}.")


def wait_for_health(process, port):
    deadline = monotonic() + 30
    while process.poll() is None and monotonic() < deadline:
        try:
            status, body = request(port, "GET", "/api/health")
            if status == 200 and json.loads(body).get("database") == "ok":
                return
        except OSError:
            pass
        sleep(0.1)
    raise RuntimeError("Disposable Grafana did not report a healthy database.")


@contextmanager
def grafana(home, lab):
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    password = secrets.token_urlsafe(24)
    auth = base64.b64encode(f"{ADMIN}:{password}".encode()).decode("ascii")
    config = lab / "replay.ini"
    config.write_text("[server]\n", encoding="utf-8")
    env = {
        "HOME": str(lab), "PATH": os.defpath, "LANG": "C.UTF-8",
        "GF_SERVER_HTTP_ADDR": "127.0.0.1",
        "GF_SERVER_HTTP_PORT": str(port),
        "GF_SERVER_ROOT_URL": f"http://127.0.0.1:{port}/",
        "GF_PATHS_DATA": str(lab / "data"),
        "GF_PATHS_LOGS": str(lab / "logs"),
        "GF_PATHS_PLUGINS": str(lab / "plugins"),
        "GF_PATHS_PROVISIONING": str(lab / "provisioning"),
        "GF_DATABASE_TYPE": "sqlite3",
        "GF_SECURITY_ADMIN_USER": ADMIN,
        "GF_SECURITY_ADMIN_PASSWORD": password,
        "GF_SECURITY_SECRET_KEY": secrets.token_urlsafe(32),
        "GF_AUTH_ANONYMOUS_ENABLED": "false",
        "GF_ANALYTICS_REPORTING_ENABLED": "false",
        "GF_ANALYTICS_CHECK_FOR_UPDATES": "false",
        "GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES": "false",
        "GF_PLUGINS_PREINSTALL_DISABLED": "true",
        "GF_UNIFIED_ALERTING_ENABLED": "false",
        "GF_LOG_MODE": "console",
        "GF_LOG_LEVEL": "warn",
    }
    with (lab / "grafana.log").open("wb") as log:
        process = subprocess.Popen(
            [home / "bin/grafana", "server", "--homepath", home, "--config", config],
            cwd=lab, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            wait_for_health(process, port)
            yield port, auth
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
    if process.returncode != 0:
        raise RuntimeError("Disposable Grafana did not shut down cleanly.")


def prepare_provisioning(lab, metric_url):
    provisioning = lab / "provisioning"
    directories = [provisioning / "datasources", provisioning / "dashboards", lab / "dashboard-files"]
    for directory in directories:
        directory.mkdir(parents=True)
    sources, providers, dashboards = directories
    source = {
        **DATASOURCE, "name": "Quartz Pier fixture", "access": "proxy", "url": metric_url,
        "jsonData": {"httpMethod": "GET", "prometheusType": "Prometheus", "prometheusVersion": "2.50.1"},
    }
    (sources / "fixture.yaml").write_text(
        json.dumps({"apiVersion": 1, "datasources": [source]}), encoding="utf-8",
    )
    provider = {
        "name": "quartz-pier", "type": "file", "orgId": 1, "allowUiUpdates": False,
        "updateIntervalSeconds": 3600, "options": {"path": str(dashboards)},
    }
    (providers / "fixture.yaml").write_text(
        json.dumps({"apiVersion": 1, "providers": [provider]}), encoding="utf-8",
    )
    return dashboards / "fixture.json"


def dashboard_bytes(uid, revision, metric):
    dashboard = {
        "uid": uid, "title": "Quartz Pier", "description": revision, "schemaVersion": 39,
        "panels": [{
            "id": 1, "title": "Fictional gauge", "type": "stat", "datasource": DATASOURCE,
            "gridPos": {"h": 6, "w": 12, "x": 0, "y": 0},
            "targets": [{
                "refId": "A", "datasource": DATASOURCE, "expr": metric, "instant": True, "range": False,
            }],
        }],
    }
    return (json.dumps(dashboard, indent=2) + "\n").encode("utf-8")


def replace_dashboard(path, data):
    staged = path.parent.parent / "staged-dashboard"
    staged.write_bytes(data)
    staged.replace(path)


def panel_value(port, auth, uid, revision, metric):
    status, body = request(port, "GET", f"/api/dashboards/uid/{uid}", auth)
    require_ok(status, "Read the provisioned dashboard")
    report = json.loads(body)
    dashboard = report["dashboard"]
    if dashboard["uid"] != uid or dashboard["description"] != revision or not report["meta"]["provisioned"]:
        raise RuntimeError("Grafana did not load the exact provisioned dashboard revision.")
    panel, = dashboard["panels"]
    target, = panel["targets"]
    if target["datasource"] != DATASOURCE or target["expr"] != metric:
        raise RuntimeError("Grafana did not return the expected saved panel query.")
    status, body = request(port, "POST", "/api/ds/query", auth, {
        "from": "now-1m", "to": "now", "queries": [target],
    })
    require_ok(status, "Query the provisioned panel")
    frames = json.loads(body)["results"][target["refId"]]["frames"]
    values = [
        value for frame in frames for index, field in enumerate(frame["schema"]["fields"])
        if field["type"] == "number" for value in frame["data"]["values"][index]
    ]
    if len(values) != 1 or type(values[0]) not in (int, float):
        raise RuntimeError("Expected exactly one numeric fixture sample.")
    return values[0]


def reload_dashboards(port, auth):
    status, _ = request(port, "POST", RELOAD, auth)
    require_ok(status, "Reload dashboard provisioning")


def check_revision(port, auth, path, seed, revision, expected_value, last_verified):
    uid, revisions = seed["uid"], seed["revisions"]
    previous_revision, previous_value = last_verified
    verified_bytes = path.read_bytes()
    verified_hash = sha256(verified_bytes).hexdigest()
    accepted = False
    restored = None
    hash_restored = False
    try:
        replace_dashboard(path, dashboard_bytes(uid, revision, revisions[revision]))
        reload_dashboards(port, auth)
        candidate = panel_value(port, auth, uid, revision, revisions[revision])
        accepted = candidate == expected_value
    finally:
        if not accepted:
            replace_dashboard(path, verified_bytes)
            reload_dashboards(port, auth)
            hash_restored = sha256(path.read_bytes()).hexdigest() == verified_hash
            restored = panel_value(port, auth, uid, previous_revision, revisions[previous_revision])
            if not hash_restored or restored != previous_value:
                raise RuntimeError("Grafana dashboard rollback could not be verified.")

    return {
        "decision": "accepted" if accepted else "rolled_back",
        "candidate_value": candidate,
        "hash_restored": hash_restored,
        "restored_value": restored,
    }


def replay(home, lab, seed, metric_url):
    uid, revisions, expected = seed["uid"], seed["revisions"], seed["expected"]
    path = prepare_provisioning(lab, metric_url)
    replace_dashboard(path, dashboard_bytes(uid, "baseline", revisions["baseline"]))
    with grafana(home, lab) as (port, auth):
        baseline = panel_value(port, auth, uid, "baseline", revisions["baseline"])
        if baseline != expected["baseline"]:
            raise RuntimeError("The baseline dashboard returned the wrong value.")
        update = check_revision(port, auth, path, seed, "verified_update",
                                expected["verified_update"], ("baseline", baseline))
        if update["decision"] != "accepted":
            raise RuntimeError("The proposed update returned the wrong value and was rolled back.")
        updated = update["candidate_value"]
        rollback = check_revision(port, auth, path, seed, "wrong_panel_value",
                                  updated, ("verified_update", updated))

    return {"baseline": baseline, "verified_update": updated, "rollback": rollback}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grafana-dir", required=True, type=Path)
    args = parser.parse_args()
    if ({name for _, name in socket.if_nameindex()} != {"lo"}
            or Path("/proc/net/route").read_text().splitlines()[1:]):
        parser.error("Run in a Linux network namespace with only loopback and no routes.")
    try:
        home = args.grafana_dir.resolve(strict=True)
        seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="grafana-provisioning-replay-", dir="/tmp") as scratch:
            with metric_fixture(seed["samples"]) as url:
                results = replay(home, Path(scratch), seed, url)
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        raise SystemExit("Replay failed while preparing or observing the fictional Grafana fixture.") from None

    passed = results == seed["expected"]
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": results}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
