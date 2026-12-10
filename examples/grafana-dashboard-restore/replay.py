"""Restore three fictional Grafana SQLite snapshots and verify the saved panel."""

import argparse
import base64
from contextlib import closing, contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from queue import Queue
import secrets
import shutil
import socket
import sqlite3
import subprocess
import tempfile
from threading import Thread
from time import monotonic, sleep, time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import ProxyHandler, Request, build_opener


HERE = Path(__file__).resolve().parent
HTTP = build_opener(ProxyHandler({}))
DATABASE = "grafana.db"
ADMIN = "replay-admin"


def json_request(base, path, auth="", payload=None, method=None):
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = f"Basic {auth}"
    data = None if payload is None else json.dumps(payload).encode()
    request = Request(base + path, data=data, headers=headers, method=method)
    try:
        response = HTTP.open(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


class MetricHandler(BaseHTTPRequestHandler):
    """Serve only the fixture's instant query over the Prometheus API."""

    def do_GET(self):
        path = urlsplit(self.path)
        sample = self.server.sample
        if path.path != "/api/v1/query" or parse_qs(path.query).get("query") != [sample["metric"]]:
            self.send_error(404)
            return
        self.server.queries.put(sample["metric"])
        value = [time(), str(sample["value"])]
        result = [{"metric": {"__name__": sample["metric"]}, "value": value}]
        data = json.dumps({"status": "success", "data": {"resultType": "vector", "result": result}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args):
        pass


@contextmanager
def metric_fixture(sample):
    with ThreadingHTTPServer(("127.0.0.1", 0), MetricHandler) as server:
        server.sample = sample
        server.queries = Queue()
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", server.queries
        finally:
            server.shutdown()
            thread.join()


def unused_port():
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        return reservation.getsockname()[1]


def wait_for_health(process, url):
    deadline = monotonic() + 30
    while monotonic() < deadline and process.poll() is None:
        try:
            status, body = json_request(url, "/api/health")
            if status == 200 and body.get("database") == "ok":
                return
        except URLError:
            pass
        sleep(0.1)
    raise RuntimeError("Disposable Grafana did not report a healthy database")


@contextmanager
def grafana(home, workspace, password, encryption_key):
    port = unused_port()
    url = f"http://127.0.0.1:{port}"
    config = workspace / "replay.ini"
    config.write_text("[server]\n", encoding="utf-8")
    env = {
        "PATH": os.defpath,
        "LANG": "C.UTF-8",
        "GF_SERVER_HTTP_ADDR": "127.0.0.1",
        "GF_SERVER_HTTP_PORT": str(port),
        "GF_SERVER_ROOT_URL": url + "/",
        "GF_PATHS_DATA": str(workspace),
        "GF_PATHS_LOGS": str(workspace / "logs"),
        "GF_PATHS_PLUGINS": str(workspace / "plugins"),
        "GF_PATHS_PROVISIONING": str(workspace / "provisioning"),
        "GF_DATABASE_TYPE": "sqlite3",
        "GF_DATABASE_PATH": str(workspace / DATABASE),
        "GF_DATABASE_WAL": "false",
        "GF_SECURITY_ADMIN_USER": ADMIN,
        "GF_SECURITY_ADMIN_PASSWORD": password,
        "GF_SECURITY_SECRET_KEY": encryption_key,
        "GF_AUTH_ANONYMOUS_ENABLED": "false",
        "GF_ANALYTICS_REPORTING_ENABLED": "false",
        "GF_ANALYTICS_CHECK_FOR_UPDATES": "false",
        "GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES": "false",
        "GF_PLUGINS_PREINSTALL_DISABLED": "true",
        "GF_UNIFIED_ALERTING_ENABLED": "false",
        "GF_LOG_MODE": "console",
        "GF_LOG_LEVEL": "warn",
    }
    auth = base64.b64encode(f"{ADMIN}:{password}".encode()).decode("ascii")
    with (workspace / "grafana.log").open("wb") as log:
        process = subprocess.Popen(
            [str(home / "bin/grafana"), "server", "--homepath", str(home), "--config", str(config)],
            cwd=workspace, env=env, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            wait_for_health(process, url)
            yield url, auth
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise RuntimeError("Disposable Grafana did not shut down cleanly") from None
        if process.returncode != 0:
            raise RuntimeError("Disposable Grafana stopped unexpectedly")


def copy_database(source, destination):
    if any(source.with_name(source.name + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise RuntimeError("SQLite sidecars remain after shutdown")
    shutil.copyfile(source, destination)
    if hashlib.sha256(source.read_bytes()).digest() != hashlib.sha256(destination.read_bytes()).digest():
        raise RuntimeError("SQLite snapshot bytes changed during copy")
    with closing(sqlite3.connect(destination.as_uri() + "?mode=ro", uri=True)) as database:
        if database.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise RuntimeError("SQLite snapshot failed quick_check")


def require_success(status, operation):
    if status != 200:
        raise RuntimeError(f"{operation} returned HTTP {status}")


def make_snapshots(start_grafana, root, seed, metric_url):
    workspace = root / "seed-instance"
    workspace.mkdir()
    datasource = dict(seed["datasource"], url=metric_url)
    with start_grafana(workspace) as (url, auth):
        status, _ = json_request(url, "/api/datasources", auth, datasource)
        require_success(status, "Create the synthetic datasource")
    copy_database(workspace / DATABASE, root / "stale_snapshot.db")

    with start_grafana(workspace) as (url, auth):
        status, _ = json_request(url, "/api/dashboards/db", auth, {"dashboard": seed["dashboard"]})
        require_success(status, "Save the synthetic dashboard")
    copy_database(workspace / DATABASE, root / "complete_restore.db")

    with start_grafana(workspace) as (url, auth):
        status, _ = json_request(url, f"/api/datasources/uid/{datasource['uid']}", auth, method="DELETE")
        require_success(status, "Remove the synthetic datasource")
    copy_database(workspace / DATABASE, root / "missing_datasource.db")


def inspect_restore(url, auth, seed):
    dashboard_uid = seed["dashboard"]["uid"]
    status, response = json_request(url, f"/api/dashboards/uid/{dashboard_uid}", auth)
    if status == 404:
        return {"healthy": True, "dashboard": "missing"}
    require_success(status, "Read the restored dashboard")
    dashboard = response["dashboard"]
    target, = dashboard["panels"][0]["targets"]
    datasource_uid = target["datasource"]["uid"]

    from_ms = str(int((time() - 60) * 1000))
    to_ms = str(int(time() * 1000))
    ds_status, _ = json_request(url, f"/api/datasources/uid/{datasource_uid}", auth)
    code, response = json_request(url, "/api/ds/query", auth, {
        "from": from_ms, "to": to_ms, "queries": [target],
    })
    result = {"healthy": True, "dashboard_uid": dashboard["uid"], "datasource_uid": datasource_uid}
    if ds_status == 404 and code == 404:
        return dict(result, query="missing_datasource")
    require_success(ds_status, "Look up the saved datasource")
    require_success(code, "Run the restored panel query")
    frames = response["results"][target["refId"]]["frames"]
    samples = [
        value
        for frame in frames
        for index, field in enumerate(frame["schema"]["fields"])
        if field["type"] == "number"
        for value in frame["data"]["values"][index]
    ]
    return dict(result, query="ok", samples=samples)


def run(root, start_grafana, seed, metric_url, queries):
    make_snapshots(start_grafana, root, seed, metric_url)
    results = {}
    for case in ("complete_restore", "stale_snapshot", "missing_datasource"):
        workspace = root / case
        workspace.mkdir()
        copy_database(root / (case + ".db"), workspace / DATABASE)
        before = queries.qsize()
        with start_grafana(workspace) as (url, auth):
            result = inspect_restore(url, auth, seed)
        results[case] = dict(result, fixture_queries=queries.qsize() - before)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grafana-dir", type=Path, required=True, help="Path to a trusted Grafana OSS distribution")
    args = parser.parse_args()
    grafana_dir = args.grafana_dir.resolve(strict=True)
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        parser.error("Run in a Linux network namespace with only loopback")
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    password, encryption_key = secrets.token_urlsafe(24), secrets.token_urlsafe(32)

    def start_grafana(workspace):
        return grafana(grafana_dir, workspace, password, encryption_key)

    with tempfile.TemporaryDirectory(prefix="grafana-restore-") as scratch:
        with metric_fixture(seed["sample"]) as (metric_url, queries):
            results = run(Path(scratch), start_grafana, seed, metric_url, queries)
    passed = results == seed["expected"]
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": results}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
