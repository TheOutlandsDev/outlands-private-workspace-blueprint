"""Verify a disposable Prometheus reload through a single-file bind mount."""

import argparse
from contextlib import ExitStack, contextmanager
from hashlib import sha256
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.parse import urlencode


HERE = Path(__file__).resolve().parent
METRIC = "harbor_fixture_gauge"


class NotReady(RuntimeError):
    """A read reached Prometheus during startup."""


@contextmanager
def exporter(value):
    body = f"# TYPE {METRIC} gauge\n{METRIC} {value}\n".encode("ascii")

    class MetricsHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/metrics":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    with HTTPServer(("127.0.0.1", 0), MetricsHandler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            yield f"127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def command(lab, name, *args):
    result = subprocess.run(
        args, cwd=lab, env={"HOME": str(lab), "PATH": os.defpath, "LANG": "C"},
        stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
    )
    if result.returncode != 0:
        raise RuntimeError(f"{name} failed for the disposable fixture ({result.returncode}).")


def write_config(path, endpoints):
    config = {
        "global": {"scrape_interval": "1s", "scrape_timeout": "500ms"},
        "scrape_configs": [
            {"job_name": job, "static_configs": [{"targets": [address]}]}
            for job, address in endpoints.items()
        ],
    }
    path.write_text(json.dumps(config), encoding="utf-8")


@contextmanager
def prometheus(binary, lab, config):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    process = subprocess.Popen(
        [binary, f"--config.file={config}", f"--storage.tsdb.path={lab / 'tsdb'}",
         f"--web.listen-address=127.0.0.1:{port}", "--web.enable-lifecycle"],
        cwd=lab, env={"HOME": str(lab), "PATH": os.defpath, "LANG": "C"},
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        yield process, port
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def request(port, method, path):
    connection = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        connection.request(method, path)
        with connection.getresponse() as response:
            if response.status == 503 and method == "GET":
                raise NotReady("Disposable Prometheus is still starting.")
            if response.status != 200:
                raise RuntimeError(f"Disposable Prometheus returned HTTP {response.status}.")
            return response.read(256_000)
    finally:
        connection.close()


def api(port, endpoint):
    payload = json.loads(request(port, "GET", "/api/v1/" + endpoint))
    if payload["status"] != "success":
        raise RuntimeError("The disposable Prometheus API did not report success.")
    return payload["data"]


def await_scrapes(process, port, endpoints, values):
    expected = sorted((name, f"http://{address}/metrics", "up") for name, address in endpoints.items())
    query = "query?" + urlencode({"query": METRIC})
    deadline = monotonic() + 15
    while process.poll() is None and monotonic() < deadline:
        try:
            active = api(port, "targets")["activeTargets"]
            actual = sorted((row["labels"]["job"], row["scrapeUrl"], row["health"]) for row in active)
            if actual == expected:
                report = api(port, query)
                samples = report["result"]
                observed = {row["metric"]["job"]: float(row["value"][1]) for row in samples}
                if report["resultType"] == "vector" and len(samples) == len(values) and observed == values:
                    return sorted(observed)
        except (OSError, NotReady):
            pass
        sleep(0.1)
    raise RuntimeError("Expected healthy targets and gauge samples did not appear within the deadline.")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def observed_state(source, mounted, original_hash, active_jobs):
    host_hash = digest(source)
    mounted_hash = digest(mounted)
    return {
        "same_file": source.samefile(mounted),
        "same_sha256": host_hash == mounted_hash,
        "mounted_sha256_is_original": mounted_hash == original_hash,
        "active_jobs": active_jobs,
    }


def replay(binary, promtool, lab, jobs):
    source = lab / "source.json"
    staged = lab / "staged.json"
    mounted = lab / "mounted.json"
    mounted.touch()
    cases = {}
    attached = False

    with ExitStack() as stack:
        endpoints = {name: stack.enter_context(exporter(value)) for name, value in jobs.items()}
        initial_job = next(iter(jobs))
        original_endpoints = {initial_job: endpoints[initial_job]}
        original_values = {initial_job: jobs[initial_job]}
        write_config(source, original_endpoints)
        write_config(staged, endpoints)
        command(lab, "Original config validation", promtool, "check", "config", source)
        command(lab, "Replacement config validation", promtool, "check", "config", staged)
        original_hash = digest(source)
        if digest(staged) == original_hash:
            raise RuntimeError("Expected different original and staged configurations.")

        try:
            command(lab, "Initial file bind", "mount", "--bind", source, mounted)
            attached = True
            with prometheus(binary, lab, mounted) as (process, port):
                active = await_scrapes(process, port, original_endpoints, original_values)
                cases["baseline"] = observed_state(source, mounted, original_hash, active)

                staged.replace(source)
                request(port, "POST", "/-/reload")
                active = await_scrapes(process, port, original_endpoints, original_values)
                cases["stale_file_bind"] = observed_state(source, mounted, original_hash, active)

                command(lab, "Scratch unmount", "umount", mounted)
                attached = False
                command(lab, "New file bind", "mount", "--bind", source, mounted)
                attached = True
                request(port, "POST", "/-/reload")
                active = await_scrapes(process, port, endpoints, jobs)
                cases["rebound_update"] = observed_state(source, mounted, original_hash, active)
        finally:
            if attached:
                command(lab, "Final scratch unmount", "umount", mounted)
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prometheus", type=Path)
    parser.add_argument("promtool", type=Path)
    args = parser.parse_args()
    if ({name for _, name in socket.if_nameindex()} != {"lo"}
            or Path("/proc/net/route").read_text().splitlines()[1:]):
        parser.error("Run in a Linux network namespace with only loopback and no routes.")
    try:
        binary, promtool = (path.resolve(strict=True) for path in (args.prometheus, args.promtool))
        seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="prometheus-bind-replay-", dir="/tmp") as scratch:
            results = replay(binary, promtool, Path(scratch), seed["jobs"])
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        raise SystemExit("Replay failed while preparing or querying the disposable fixture.") from None
    passed = results == seed["expected"]
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": results}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
