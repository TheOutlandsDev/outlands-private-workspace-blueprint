"""Drive a fictional metric through a real Prometheus and Alertmanager."""

import argparse
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.parse import urlencode


HERE = Path(__file__).resolve().parent
METRIC = "bramble_works_fixture_gauge"
JOB = "bramble-works"
INSTANCE = "bramble-works-fixture"
ALERT = "BrambleWorksGaugeHigh"
RECEIVER = "fixture-webhook"


class QuietHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass


@contextmanager
def serve(handler):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def exporter(state):
    class MetricsHandler(QuietHandler):
        def do_GET(self):
            if self.path != "/metrics":
                self.send_error(404)
                return
            body = f"# TYPE {METRIC} gauge\n{METRIC} {state['value']}\n".encode("ascii")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return serve(MetricsHandler)


def webhook(inbox):
    class WebhookHandler(QuietHandler):
        def do_POST(self):
            if self.path != "/fixture":
                self.send_error(404)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 64_000:
                    raise ValueError("Invalid fixture webhook length.")
                payload = json.loads(self.rfile.read(size))
            except (ValueError, UnicodeError):
                self.send_error(400)
                return
            inbox.put(payload)
            self.send_response(204)
            self.end_headers()

    return serve(WebhookHandler)


def reserve_ports():
    with socket.socket() as first, socket.socket() as second:
        for reservation in (first, second):
            reservation.bind(("127.0.0.1", 0))
        return first.getsockname()[1], second.getsockname()[1]


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def prepare(lab, exporter_port, webhook_port, alertmanager_port, threshold):
    rules = lab / "rules.json"
    prom_config = lab / "prometheus.json"
    manager_config = lab / "alertmanager.json"
    write_json(rules, {"groups": [{"name": "fixture-lifecycle", "rules": [{
        "alert": ALERT, "expr": f"{METRIC} > {threshold}",
        "labels": {"severity": "warning"},
    }]}]})
    write_json(prom_config, {
        "global": {"scrape_interval": "1s", "scrape_timeout": "700ms", "evaluation_interval": "1s"},
        "rule_files": [str(rules)],
        "scrape_configs": [{"job_name": JOB, "static_configs": [{
            "targets": [f"127.0.0.1:{exporter_port}"], "labels": {"instance": INSTANCE},
        }]}],
        "alerting": {"alertmanagers": [{"static_configs": [{
            "targets": [f"127.0.0.1:{alertmanager_port}"],
        }]}]},
    })
    write_json(manager_config, {
        "route": {"receiver": RECEIVER, "group_by": ["alertname"], "group_wait": "200ms",
                  "group_interval": "1s", "repeat_interval": "1h"},
        "receivers": [{"name": RECEIVER, "webhook_configs": [{
            "url": f"http://127.0.0.1:{webhook_port}/fixture", "send_resolved": True,
        }]}],
    })
    return prom_config, manager_config


@contextmanager
def service(lab, *command):
    process = subprocess.Popen(
        command, cwd=lab, env={"HOME": str(lab), "PATH": os.defpath, "LANG": "C"},
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    if process.returncode != 0:
        raise RuntimeError("A disposable service did not shut down cleanly.")


def get(port, path):
    connection = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        connection.request("GET", path)
        with connection.getresponse() as response:
            return response.status, response.read(128_000)
    finally:
        connection.close()


def api(port, endpoint):
    status, body = get(port, "/api/v1/" + endpoint)
    if status == 503:
        return None
    if status != 200:
        raise RuntimeError(f"Disposable Prometheus API returned HTTP {status}.")
    report = json.loads(body)
    if report["status"] != "success":
        raise RuntimeError("Disposable Prometheus API did not report success.")
    return report["data"]


def samples(port, expression):
    report = api(port, "query?" + urlencode({"query": expression}))
    if report is None:
        return []
    if report["resultType"] != "vector":
        raise RuntimeError("Expected Prometheus instant vector results.")
    return [float(sample["value"][1]) for sample in report["result"]]


def rule_state(port):
    report = api(port, "rules?type=alert")
    if report is None:
        return None
    matching = [rule for group in report["groups"] for rule in group["rules"] if rule["name"] == ALERT]
    if len(matching) != 1:
        raise RuntimeError("Expected a single fixture alert rule.")
    rule = matching[0]
    return rule["state"] if rule["health"] == "ok" else None


def wait_for(process, condition, message):
    deadline = monotonic() + 20
    while process.poll() is None and monotonic() < deadline:
        try:
            if condition():
                return
        except OSError:
            pass
        sleep(0.1)
    raise RuntimeError(message)


def expect_silence(inbox, seconds):
    try:
        inbox.get(timeout=seconds)
    except Empty:
        return
    raise RuntimeError("Unexpected alert delivered during the quiet window.")


def notification(inbox, status):
    try:
        payload = inbox.get(timeout=20)
    except Empty:
        raise RuntimeError(f"Missing {status} fixture webhook.") from None
    if payload["receiver"] != RECEIVER or payload["status"] != status or len(payload["alerts"]) != 1:
        raise RuntimeError(f"Unexpected {status} fixture webhook envelope.")
    alert = payload["alerts"][0]
    labels = {"alertname": ALERT, "instance": INSTANCE, "job": JOB, "severity": "warning"}
    if alert["status"] != status or alert["labels"] != labels:
        raise RuntimeError(f"Unexpected {status} fixture alert state or labels.")
    fingerprint = alert["fingerprint"]
    if not re.fullmatch(r"[0-9a-f]{16}", fingerprint):
        raise RuntimeError("Alertmanager did not provide the fixture alert fingerprint.")
    return fingerprint


def run(lab, prometheus, alertmanager, seed):
    state = {"value": seed["gauges"]["healthy"]}
    inbox = Queue()
    with exporter(state) as metrics_port, webhook(inbox) as webhook_port:
        port, manager_port = reserve_ports()
        prom_config, manager_config = prepare(lab, metrics_port, webhook_port, manager_port, seed["threshold"])
        with service(lab, alertmanager, f"--config.file={manager_config}", "--storage.path=manager-data",
                     f"--web.listen-address=127.0.0.1:{manager_port}", "--cluster.listen-address=") as manager:
            wait_for(manager, lambda: get(manager_port, "/-/ready")[0] == 200,
                     "Disposable Alertmanager did not become ready.")
            with service(lab, prometheus, f"--config.file={prom_config}", "--storage.tsdb.path=prom-data",
                         f"--web.listen-address=127.0.0.1:{port}") as prom:
                wait_for(prom, lambda: get(port, "/-/ready")[0] == 200,
                         "Disposable Prometheus did not become ready.")
                results = {}
                for case, expected_rule in (("healthy", "inactive"), ("firing", "firing"),
                                            ("resolved", "inactive")):
                    value = seed["gauges"][case]
                    state["value"] = value
                    wait_for(prom, lambda: samples(port, METRIC) == [value]
                             and samples(port, f'up{{job="{JOB}"}}') == [1.0]
                             and rule_state(port) == expected_rule,
                             f"Prometheus did not scrape and evaluate the {case} fixture.")
                    if case == "healthy":
                        expect_silence(inbox, 2.2)
                        results[case] = {"gauge": value, "rule_state": expected_rule, "notifications": 0}
                    elif case == "firing":
                        fired = notification(inbox, "firing")
                        results[case] = {"gauge": value, "rule_state": expected_rule, "notifications": 1}
                    else:
                        resolved = notification(inbox, "resolved")
                        expect_silence(inbox, 1.2)
                        results[case] = {"gauge": value, "rule_state": expected_rule,
                                         "notifications": 1, "same_fingerprint": fired == resolved}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prometheus", required=True, type=Path)
    parser.add_argument("--alertmanager", required=True, type=Path)
    args = parser.parse_args()
    if ({name for _, name in socket.if_nameindex()} != {"lo"}
            or Path("/proc/net/route").read_text().splitlines()[1:]):
        parser.error("Run in a Linux network namespace with only loopback and no external routes.")
    try:
        prometheus = args.prometheus.resolve(strict=True)
        alertmanager = args.alertmanager.resolve(strict=True)
        seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="alert-lifecycle-replay-", dir="/tmp") as scratch:
            results = run(Path(scratch), prometheus, alertmanager, seed)
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        raise SystemExit("Replay failed while preparing or reading the fictional fixture.") from None
    passed = results == seed["expected"]
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": results}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
