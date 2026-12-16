"""Verify three fictional Node Command cases with disposable Grafana and Prometheus."""
import argparse
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import URLError


HERE = Path(__file__).resolve().parent
CASES = ("within_bounds", "low_disk", "missing_memory")
METRICS = ("cpu_busy_percent", "available_memory_percent", "filesystem_free_percent")
METRIC_PREFIX = "outlands_node_"
DATASOURCE = {"type": "prometheus", "uid": "node-command-prom"}
JOB = "node-command-fixture"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


@contextmanager
def start_prometheus(binary, lab, cases, scrape):
    with socket.socket() as candidate:
        candidate.bind(("127.0.0.1", 0))
        port = candidate.getsockname()[1]
    config = lab / "prometheus.json"
    write(config, {
        "global": {"scrape_interval": "1s", "scrape_timeout": "1s"},
        "scrape_configs": [{
            "job_name": JOB,
            "static_configs": [
                {"targets": [f"127.0.0.1:{target}"], "labels": {"scenario": case, "instance": "fictional-node"}}
                for case, target in cases.items()
            ],
        }],
    })
    with (lab / "prometheus.log").open("wb") as log:
        process = subprocess.Popen(
            [binary, f"--config.file={config}", f"--storage.tsdb.path={lab / 'tsdb'}",
             f"--web.listen-address=127.0.0.1:{port}"],
            cwd=lab, env={"PATH": os.defpath, "LANG": "C.UTF-8"},
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            deadline = monotonic() + 25
            while process.poll() is None and monotonic() < deadline:
                try:
                    samples = scrape(port, f'up{{job="{JOB}"}}')
                    ready = {sample["metric"]["scenario"] for sample in samples if float(sample["value"][1]) == 1}
                    if ready == set(CASES):
                        break
                except URLError:
                    pass
                sleep(0.15)
            else:
                raise RuntimeError("Prometheus did not scrape all three fictional targets.")
            yield port
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
    require(process.returncode == 0, "Disposable Prometheus did not shut down cleanly.")


def provision(lab, prometheus_port):
    sources = lab / "provisioning" / "datasources"
    providers = lab / "provisioning" / "dashboards"
    dashboards = lab / "dashboard-files"
    for directory in (sources, providers, dashboards):
        directory.mkdir(parents=True)
    write(sources / "metrics.yaml", {"apiVersion": 1, "datasources": [{
        **DATASOURCE, "name": "Node Command fictional metrics", "access": "proxy",
        "url": f"http://127.0.0.1:{prometheus_port}",
        "jsonData": {"httpMethod": "GET", "prometheusType": "Prometheus"},
    }]})
    write(providers / "dashboard.yaml", {"apiVersion": 1, "providers": [{
        "name": "node-command", "type": "file", "allowUiUpdates": False,
        "options": {"path": str(dashboards)},
    }]})
    dashboard = HERE / "dashboard.json"
    (dashboards / dashboard.name).write_bytes(dashboard.read_bytes())


def check_panels(grafana_port, auth, request, seed):
    status, body = request(grafana_port, "GET", "/api/dashboards/uid/node-command-fixture", auth)
    require(status == 200, "Grafana did not load the dashboard.")
    saved = json.loads(body)
    require(saved["meta"]["provisioned"], "Expected a provisioned dashboard.")
    panels = saved["dashboard"]["panels"]
    require(len(panels) == len(METRICS), "The saved dashboard does not have three panels.")

    results = {}
    for case in CASES:
        actual = {}
        for metric, panel in zip(METRICS, panels):
            target, = panel["targets"]
            expected_query = METRIC_PREFIX + metric + '{job="' + JOB + '",scenario="$scenario"}'
            require(target["expr"] == expected_query and target["datasource"] == DATASOURCE
                    and target["instant"] and not target["range"], "Saved panel query differs from the fixture.")
            query = {**target, "expr": target["expr"].replace("$scenario", case)}
            status, body = request(grafana_port, "POST", "/api/ds/query", auth,
                                   {"from": "now-5m", "to": "now", "queries": [query]})
            require(status == 200, "Grafana failed to query the saved panel.")
            result = json.loads(body)["results"][query["refId"]]
            require(result.get("status", 200) == 200 and not result.get("error"), "A panel query returned an error.")
            values = [
                value for frame in result["frames"] for index, field in enumerate(frame["schema"]["fields"])
                if field["type"] == "number" for value in frame["data"]["values"][index]
            ]
            expected = [seed[case][metric]] if metric in seed[case] else []
            require(values == expected, f"{case}: unexpected response for {metric}.")
            actual[metric] = values[0] if values else None
        results[case] = actual
    return results


def run(args, lab):
    prometheus_tools = runpy.run_path(str(HERE.parent / "cadvisor-scrape-privacy" / "replay.py"))
    grafana_tools = runpy.run_path(str(HERE.parent / "grafana-dashboard-provisioning-rollback" / "replay.py"))
    seed = read(HERE / "seed.json")
    require(seed.keys() == set(CASES), "Expected three fictional metric cases.")
    require(all(counts.keys() <= set(METRICS) and all(type(value) is int and 0 <= value <= 100
                for value in counts.values()) for counts in seed.values()), "Invalid fictional percentages.")
    with ExitStack() as stack:
        sources = {}
        for case, metrics in seed.items():
            body = "".join(f"{METRIC_PREFIX}{metric} {value}\n" for metric, value in metrics.items()).encode()
            sources[case] = stack.enter_context(prometheus_tools["fixture_endpoint"](body))
        prometheus_port = stack.enter_context(
            start_prometheus(args.prometheus, lab, sources, prometheus_tools["vector"])
        )
        provision(lab, prometheus_port)
        grafana_port, auth = stack.enter_context(grafana_tools["grafana"](args.grafana_dir, lab))
        results = check_panels(grafana_port, auth, grafana_tools["request"], seed)
        browser = None
        if args.browser:
            completed = subprocess.run(
                ["node", HERE / "browser_check.cjs"], input=json.dumps({"port": grafana_port, "auth": auth}),
                capture_output=True, text=True, timeout=75,
            )
            require(completed.returncode == 0, "Chromium verification failed: " + completed.stderr.strip())
            browser = json.loads(completed.stdout)
            require(browser["result"] == "PASS", "Chromium did not report a passing replay.")
    for port in (*sources.values(), prometheus_port, grafana_port):
        with socket.socket() as probe:
            probe.settimeout(1)
            require(probe.connect_ex(("127.0.0.1", port)) != 0, "A replay listener remained open.")
    return results, browser


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prometheus", type=Path, required=True)
    parser.add_argument("--grafana-dir", type=Path, required=True)
    parser.add_argument("--browser", action="store_true", help="Verify rendered panels in cached Chromium.")
    args = parser.parse_args()
    if ({name for _, name in socket.if_nameindex()} != {"lo"}
            or Path("/proc/net/route").read_text().splitlines()[1:]):
        parser.error("Run in a Linux network namespace with only loopback and no routes.")
    try:
        args.prometheus = args.prometheus.resolve(strict=True)
        args.grafana_dir = args.grafana_dir.resolve(strict=True)
        with TemporaryDirectory(prefix="node-command-") as directory:
            cases, browser = run(args, Path(directory))
        require(not Path(directory).exists(), "Temporary replay state remained on disk.")
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        raise SystemExit("Could not run the disposable Node Command replay.") from None
    print(json.dumps({"result": "PASS", "cases": cases, "browser": browser,
                      "listeners_closed": True, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
