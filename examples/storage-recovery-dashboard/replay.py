"""Verify Storage & Recovery panels and exact alert sets from a fictional drill."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import runpy
import socket
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urlencode


HERE = Path(__file__).resolve().parent
DRILL = HERE.parent / "seeded-backup-recovery-drill"
RULES = HERE.parent / "backup-readiness-alerting" / "rules.yml"
SOURCE = {"type": "prometheus", "uid": "storage-recovery-prom"}


def load(name):
    return runpy.run_path(str(HERE.parent / name / "replay.py"))


def write(path, document):
    path.write_text(json.dumps(document), encoding="utf-8")


def metrics_body(case, alerting, max_age_hours):
    service = alerting["SERVICE"]
    status = case["status"]
    age = case["age_seconds"]
    return (
        f'{alerting["METRIC"]}{{service="{service}",state="{status}"}} 1\n'
        f'fictional_recovery_backup_age_hours{{service="{service}"}} {age / 3600:g}\n'
        f'fictional_recovery_backup_fresh{{service="{service}"}} {int(age <= max_age_hours * 3600)}\n'
        f'fictional_recovery_restore_verified{{service="{service}"}} {int(case["receipt_matches"])}\n'
    ).encode("ascii")


def configure_prometheus(lab, endpoints):
    path = lab / "prometheus.json"
    write(path, {
        "global": {"scrape_interval": "1s", "scrape_timeout": "700ms", "evaluation_interval": "1s"},
        "rule_files": [str(RULES)],
        "scrape_configs": [{
            "job_name": "storage-recovery-fixture",
            "static_configs": [
                {"targets": [f"127.0.0.1:{port}"], "labels": {"scenario": case, "instance": "fictional-recovery"}}
                for case, port in endpoints.items()
            ],
        }],
    })
    return path


def verify_alerts(prometheus, process, port, cases):
    expected = {name: case["firing_alerts"] for name, case in cases.items()}
    rule_names = sorted(name for alerts in expected.values() for name in alerts)
    observed = None

    def matches():
        nonlocal observed
        rules = prometheus["api"](port, "rules?type=alert")
        if rules is None:
            return False
        active_rules = [rule for group in rules["groups"] for rule in group["rules"]]
        if (sorted(rule["name"] for rule in active_rules) != rule_names
                or any(rule["health"] != "ok" for rule in active_rules)):
            return False
        query = urlencode({"query": 'ALERTS{alertstate="firing"}'})
        data = prometheus["api"](port, "query?" + query)
        if data is None or data["resultType"] != "vector":
            return False
        actual = {case: [] for case in cases}
        for sample in data["result"]:
            labels = sample["metric"]
            scenario = labels.get("scenario")
            if scenario not in actual or float(sample["value"][1]) != 1:
                return False
            actual[scenario].append(labels["alertname"])
        observed = {case: sorted(names) for case, names in actual.items()}
        return observed == expected

    prometheus["wait_for"](process, matches, "Prometheus did not produce the exact expected firing alert sets.")
    return observed


def provision(lab, port):
    sources = lab / "provisioning" / "datasources"
    providers = lab / "provisioning" / "dashboards"
    dashboards = lab / "dashboard-files"
    for directory in (sources, providers, dashboards):
        directory.mkdir(parents=True)
    write(sources / "metrics.yaml", {"apiVersion": 1, "datasources": [{
        **SOURCE, "name": "Fictional backup evidence", "access": "proxy",
        "url": f"http://127.0.0.1:{port}", "jsonData": {"httpMethod": "GET", "prometheusType": "Prometheus"},
    }]})
    write(providers / "dashboard.yaml", {"apiVersion": 1, "providers": [{
        "name": "storage-recovery", "type": "file", "allowUiUpdates": False,
        "options": {"path": str(dashboards)},
    }]})
    dashboard = HERE / "dashboard.json"
    (dashboards / dashboard.name).write_bytes(dashboard.read_bytes())


def run(args, lab):
    drill = load("seeded-backup-recovery-drill")
    prometheus = load("prometheus-alertmanager-alert-lifecycle")
    scrape = load("cadvisor-scrape-privacy")
    grafana = load("grafana-dashboard-provisioning-rollback")
    seed = json.loads((DRILL / "seed.json").read_text(encoding="utf-8"))
    alerting, _, cases = drill["build_tests"](lab, seed)
    with ExitStack() as stack:
        endpoints = {
            name: stack.enter_context(scrape["fixture_endpoint"](metrics_body(case, alerting, seed["max_age_hours"])))
            for name, case in cases.items()
        }
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            prom_port = reservation.getsockname()[1]
        config = configure_prometheus(lab, endpoints)
        process = stack.enter_context(prometheus["service"](
            lab, args.prometheus, f"--config.file={config}", f"--storage.tsdb.path={lab / 'tsdb'}",
            f"--web.listen-address=127.0.0.1:{prom_port}",
        ))
        firing = verify_alerts(prometheus, process, prom_port, cases)
        provision(lab, prom_port)
        grafana_port, auth = stack.enter_context(grafana["grafana"](args.grafana_dir, lab))
        result = subprocess.run(
            ["node", HERE / "browser_check.cjs"], input=json.dumps({"port": grafana_port, "auth": auth}),
            capture_output=True, text=True, timeout=95,
        )
        drill["require"](result.returncode == 0, "Chromium verification failed: " + result.stderr.strip())
        browser = json.loads(result.stdout)
        drill["require"](browser["result"] == "PASS", "Chromium did not report a passing replay.")
    for port in (*endpoints.values(), prom_port, grafana_port):
        with socket.socket() as probe:
            probe.settimeout(1)
            drill["require"](probe.connect_ex(("127.0.0.1", port)) != 0, "A replay listener remained open.")
    return firing, browser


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
        with TemporaryDirectory(prefix="storage-recovery-") as directory:
            firing, browser = run(args, Path(directory))
        if Path(directory).exists():
            raise RuntimeError("Temporary replay state remained on disk.")
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, sqlite3.Error, subprocess.SubprocessError):
        raise SystemExit("Could not run the disposable Storage & Recovery replay.") from None
    print(json.dumps({"result": "PASS", "prometheus_firing_alerts": firing, "browser": browser,
                      "listeners_closed": True, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
