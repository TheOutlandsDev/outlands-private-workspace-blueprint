"""Check stored samples from a fictional cAdvisor scrape."""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener


HERE = Path(__file__).resolve().parent
JOB = "fixture-cadvisor"
SELECTOR = '{__name__=~"container_.+",job="fixture-cadvisor"}'
HTTP = build_opener(ProxyHandler({}))


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def require_isolated_network():
    rows = Path("/proc/net/dev").read_text().splitlines()[2:]
    interfaces = [row.split(":", 1)[0].strip() for row in rows]
    routes = Path("/proc/net/route").read_text().splitlines()[1:]
    require(interfaces == ["lo"] and not routes, "Run in an isolated network namespace.")


@contextmanager
def fixture_endpoint(body):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/metrics":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


@contextmanager
def start_prometheus(binary, workspace, fixture_port):
    config = json.loads((HERE / "prometheus.example.json").read_text(encoding="utf-8"))
    config["scrape_configs"][0]["static_configs"][0]["targets"] = [f"127.0.0.1:{fixture_port}"]
    config_path = workspace / "prometheus.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    process = subprocess.Popen(
        [
            binary, f"--config.file={config_path}", f"--storage.tsdb.path={workspace / 'tsdb'}",
            f"--web.listen-address=127.0.0.1:{port}",
        ],
        cwd=workspace, env={"HOME": str(workspace), "PATH": os.defpath, "LANG": "C"},
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        yield process, port
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def api(port, endpoint, **params):
    address = f"http://127.0.0.1:{port}/api/v1/{endpoint}?{urlencode(params)}"
    with HTTP.open(address, timeout=2) as response:
        payload = json.load(response)
    require(payload["status"] == "success", "Prometheus query failed.")
    return payload["data"]


def vector(port, expression):
    data = api(port, "query", query=expression)
    require(data["resultType"] == "vector", "Unexpected Prometheus response type.")
    return data["result"]


def scrape_value(port, metric):
    result = vector(port, f'{metric}{{job="{JOB}"}}')
    return float(result[0]["value"][1]) if len(result) == 1 else None


def await_scrape(process, port):
    deadline = monotonic() + 25
    while monotonic() < deadline and process.poll() is None:
        try:
            if scrape_value(port, "up") == 1:
                return
        except URLError:
            pass
        sleep(0.15)
    raise RuntimeError("Disposable Prometheus did not report a successful scrape.")


def check_results(port, seed):
    expected = seed["expected_values"]
    samples = vector(port, f'container_memory_working_set_bytes{{job="{JOB}"}}')
    actual = {sample["metric"].get("workload"): float(sample["value"][1]) for sample in samples}
    require(len(samples) == len(expected) and actual == expected,
            "Approved workload readings or aliases differ from the seed.")
    print("PASS approved readings: both workload aliases and memory values matched.")

    series = api(port, "series", **{"match[]": SELECTOR})
    approved_metric = "container_memory_working_set_bytes"
    retained = [labels for labels in series if labels.get("__name__") == approved_metric]
    require(
        all(set(labels) == {"__name__", "workload", "job", "instance"} for labels in retained)
        and all(labels["job"] == JOB and labels["instance"] == "fixture-exporter" for labels in retained),
        "Stored memory series contain unexpected labels or label values.",
    )
    print("PASS private labels: stored series contain only the approved label set.")

    expected_series = [
        {"__name__": approved_metric, "workload": name, "job": JOB, "instance": "fixture-exporter"}
        for name in expected
    ]
    require(
        len(series) == len(expected_series) and all(labels in series for labels in expected_series)
        and scrape_value(port, "scrape_samples_scraped") == len(seed["samples"])
        and scrape_value(port, "scrape_samples_post_metric_relabeling") == len(expected),
        "Unexpected series retained or a scrape did not process the complete fixture.",
    )
    print("PASS unapproved samples: the extra workload and metric were filtered before ingestion.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prometheus", required=True, type=Path, help="path to a Prometheus executable")
    args = parser.parse_args()
    try:
        require_isolated_network()
        binary = args.prometheus.resolve(strict=True)
        seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
        body = ("\n".join(seed["samples"]) + "\n").encode("utf-8")
        with TemporaryDirectory(prefix="cadvisor-scrape-", dir="/tmp") as scratch, fixture_endpoint(body) as port:
            with start_prometheus(binary, Path(scratch).resolve(), port) as (process, api_port):
                await_scrape(process, api_port)
                check_results(api_port, seed)
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        raise SystemExit("Replay failed while preparing or querying the disposable scrape.") from None
    print("PASS cAdvisor scrape privacy: 3/3 cases.")


if __name__ == "__main__":
    main()
