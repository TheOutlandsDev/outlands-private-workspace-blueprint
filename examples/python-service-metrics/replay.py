"""Check fictional HTTP request metrics with disposable loopback Prometheus."""

import argparse
from collections import Counter
from contextlib import ExitStack, contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
from socket import create_connection
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.parse import urlencode, urlsplit


HERE = Path(__file__).resolve().parent
LOOPBACK = "127.0.0.1"
PROMETHEUS_PORT = 9090
JOB = "fixture-python-service"
INSTANCE = "alder-metrics-demo"
METRIC = "template_http_requests_total"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def require_isolated_network():
    rows = Path("/proc/net/dev").read_text().splitlines()[2:]
    interfaces = [row.split(":", 1)[0].strip() for row in rows]
    routes = Path("/proc/net/route").read_text().splitlines()[1:]
    require(interfaces == ["lo"] and not routes, "Run in a fresh loopback-only network namespace.")


def route_result(path):
    if path == "/healthz":
        return "/healthz", 200
    if re.fullmatch(r"/widgets/[a-z0-9-]+", path):
        return "/widgets/{id}", 200
    return "unmatched", 404


@contextmanager
def fixture_endpoint():
    counts = Counter()

    class RequestHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/metrics/":
                rows = [
                    f"# HELP {METRIC} Completed requests by route template and status.",
                    f"# TYPE {METRIC} counter",
                ]
                rows.extend(
                    f'{METRIC}{{route="{route}",status="{status}"}} {value}'
                    for (route, status), value in sorted(counts.items())
                )
                body = ("\n".join(rows) + "\n").encode("ascii")
                code, content_type = 200, "text/plain; version=0.0.4; charset=utf-8"
            else:
                route, code = route_result(path)
                counts[route, code] += 1
                body, content_type = b"", "text/plain; charset=utf-8"

            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format, *args):
            """Keep raw request targets out of log output."""

    with HTTPServer((LOOPBACK, 0), RequestHandler) as server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join()


@contextmanager
def start_prometheus(binary, workspace, fixture_port):
    config = {
        "global": {"scrape_interval": "1s", "scrape_timeout": "500ms"},
        "scrape_configs": [{
            "job_name": JOB,
            "metrics_path": "/metrics/",
            "static_configs": [{
                "targets": [f"{LOOPBACK}:{fixture_port}"],
                "labels": {"instance": INSTANCE},
            }],
        }],
    }
    config_path = workspace / "prometheus.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    with subprocess.Popen(
        [
            str(binary), f"--config.file={config_path}", f"--storage.tsdb.path={workspace / 'tsdb'}",
            f"--web.listen-address={LOOPBACK}:{PROMETHEUS_PORT}",
        ],
        cwd=workspace,
        env={"HOME": str(workspace), "PATH": os.defpath, "LANG": "C"},
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ) as process:
        try:
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
                    raise RuntimeError("Disposable Prometheus required a forced stop.") from None


def get(port, path):
    connection = HTTPConnection(LOOPBACK, port, timeout=2)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def api(endpoint, **params):
    status, body = get(PROMETHEUS_PORT, f"/api/v1/{endpoint}?{urlencode(params)}")
    if status == 503:
        raise ConnectionError("Prometheus API unavailable.")
    require(status == 200, "Prometheus API returned an error.")
    payload = json.loads(body)
    require(payload["status"] == "success", "Prometheus query failed.")
    return payload["data"]


def vector(metric):
    data = api("query", query=f'{metric}{{job="{JOB}"}}')
    require(data["resultType"] == "vector", "Unexpected Prometheus response type.")
    return data["result"]


def up():
    rows = vector("up")
    if not rows:
        return None
    require(
        len(rows) == 1 and rows[0]["metric"] == {"__name__": "up", "job": JOB, "instance": INSTANCE},
        "Unexpected scrape status series.",
    )
    return float(rows[0]["value"][1])


def counts():
    return sorted(
        [row["metric"]["route"], row["metric"]["status"], float(row["value"][1])]
        for row in vector(METRIC)
    )


def await_value(process, observe, expected, description):
    deadline = monotonic() + 20
    while monotonic() < deadline and process.poll() is None:
        try:
            actual = observe()
        except OSError:
            pass
        else:
            if actual == expected:
                return
        sleep(0.15)
    raise RuntimeError(f"Prometheus did not observe {description}.")


def send_requests(port, requests):
    for path, expected in requests:
        status, _body = get(port, path)
        require(status == expected, "Fictional request returned an unexpected status.")


def check_privacy(port, expected, canaries):
    status, body = get(port, "/metrics/")
    require(status == 200, "Metrics endpoint did not respond.")
    raw_metrics = body.decode("utf-8")
    series = api("series", **{"match[]": f'{{job="{JOB}"}}'})
    require(
        all(canary not in raw_metrics and canary not in json.dumps(series) for canary in canaries),
        "A fictional request identifier escaped into metrics.",
    )
    expected_series = [
        {"__name__": METRIC, "job": JOB, "instance": INSTANCE, "route": route, "status": code}
        for route, code, _value in expected
    ]
    counters = [labels for labels in series if labels.get("__name__") == METRIC]
    require(
        len(counters) == len(expected_series) and all(labels in counters for labels in expected_series),
        "Stored request counter labels differ from the fixture.",
    )


def require_closed(port, service):
    try:
        with create_connection((LOOPBACK, port), timeout=2):
            raise RuntimeError(f"{service} still accepts connections after teardown.")
    except ConnectionRefusedError:
        return


def replay(binary, seed, workspace):
    exact = seed["exact_counts"]
    privacy = seed["route_privacy"]
    with ExitStack() as services:
        with fixture_endpoint() as port:
            process = services.enter_context(start_prometheus(binary, workspace, port))
            await_value(process, up, 1, "a successful initial scrape")
            require(counts() == [], "Unexpected request counters before the seeded traffic.")

            send_requests(port, exact["requests"])
            await_value(process, counts, exact["expected"], "the exact HTTP counts")

            send_requests(port, privacy["requests"])
            await_value(process, counts, privacy["expected"], "the approved route-template counts")
            check_privacy(port, privacy["expected"], privacy["canaries"])

        require_closed(port, "Python fixture service")
        await_value(process, up, seed["scrape_failure"]["expected_up"], "a failed scrape after service stop")

    require(process.returncode == 0, "Disposable Prometheus did not exit cleanly.")
    require_closed(PROMETHEUS_PORT, "Prometheus")
    return [
        {"case": "exact-counts", "counters": exact["expected"]},
        {"case": "route-privacy", "counters": privacy["expected"], "canaries_absent": True},
        {"case": "scrape-failure", "up": seed["scrape_failure"]["expected_up"]},
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prometheus", required=True, type=Path, help="path to a trusted Prometheus executable")
    args = parser.parse_args()
    try:
        require_isolated_network()
        binary = args.prometheus.resolve(strict=True)
        seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="python-service-metrics-") as directory:
            scratch = Path(directory).resolve()
            results = replay(binary, seed, scratch)
        require(not scratch.exists(), "Temporary replay files remain.")
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        raise SystemExit("Replay failed while running the disposable metrics test.") from None

    print(json.dumps({
        "cases": results, "fixture_listener_closed": True,
        "prometheus_listener_closed": True, "scratch_removed": True,
    }, indent=2))


if __name__ == "__main__":
    main()
