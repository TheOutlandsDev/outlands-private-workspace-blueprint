"""Translate seeded backup receipt verdicts into Prometheus alert rule tests."""
import argparse
from datetime import timedelta
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent / "backup-freshness-restore-evidence"
SERVICE = "copper-orchard"
METRIC = "fictional_copper_orchard_backup_readiness"
EXPECTED_ALERTS = {
    "fresh_matching_restore": None,
    "stale_despite_recent_success": "CopperOrchardBackupStale",
    "restore_evidence_for_different_artifact": "CopperOrchardRestoreUnverified",
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def test_group(name, status, expected_alert):
    require(status in {"ready", "stale", "restore_unverified"}, "Unexpected seeded backup verdict.")
    labels = f'service="{SERVICE}",state="{status}"'
    samples = []
    if expected_alert is not None:
        alert_labels = f'alertname="{expected_alert}",alertstate="firing",severity="warning",{labels}'
        samples = [{"labels": f"ALERTS{{{alert_labels}}}", "value": 1}]

    # Checking the whole firing series also fails if an extra rule fires.
    return {
        "name": name,
        "input_series": [{"series": f"{METRIC}{{{labels}}}", "values": "1 1"}],
        "promql_expr_test": [{"expr": 'ALERTS{alertstate="firing"}',
                             "eval_time": "1m", "exp_samples": samples}],
    }


def build_tests():
    implementation = runpy.run_path(str(EVIDENCE / "replay.py"))
    seed = json.loads((EVIDENCE / "seed.json").read_text(encoding="utf-8"))
    as_of = implementation["utc_timestamp"](seed["as_of"])
    max_age = timedelta(hours=seed["max_age_hours"])
    cases = seed["cases"]
    require(len(cases) == len(EXPECTED_ALERTS) and
            {case["name"] for case in cases} == EXPECTED_ALERTS.keys(),
            "Expected all three Copper Orchard receipt cases.")

    groups, results = [], {}
    for case in cases:
        name = case["name"]
        require(case["service"] == SERVICE, "Expected the fictional Copper Orchard service.")
        observed = implementation["evaluate"](case, as_of, max_age)
        require(observed == case["expected"], f"{name}: receipt verdict differs from its fixture.")
        status = observed["status"]
        expected_alert = EXPECTED_ALERTS[name]
        groups.append(test_group(name, status, expected_alert))
        results[name] = {
            "status": status,
            "age_hours": observed["age_seconds"] / 3600,
            "firing_alerts": [] if expected_alert is None else [expected_alert],
        }
    return {"rule_files": ["rules.yml"], "evaluation_interval": "1m", "tests": groups}, results


def run_promtool(promtool, scratch, *args):
    result = subprocess.run(
        [promtool, *args], cwd=scratch, env={"HOME": str(scratch), "PATH": os.defpath,
                                             "LC_ALL": "C", "TZ": "UTC"},
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
    )
    require(result.returncode == 0, f"promtool {' '.join(args)} failed (exit {result.returncode}).")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--promtool", required=True, type=Path, help="path to a trusted promtool binary")
    args = parser.parse_args()
    try:
        promtool = args.promtool.resolve(strict=True)
        tests, cases = build_tests()
        with TemporaryDirectory(prefix="backup-readiness-", dir="/tmp") as directory:
            scratch = Path(directory)
            shutil.copyfile(HERE / "rules.yml", scratch / "rules.yml")
            (scratch / "replay.test.yml").write_text(json.dumps(tests), encoding="utf-8")
            run_promtool(promtool, scratch, "check", "rules", "rules.yml")
            run_promtool(promtool, scratch, "test", "rules", "replay.test.yml")
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, TypeError, ValueError, subprocess.TimeoutExpired):
        raise SystemExit("Replay failed while preparing the fictional tests or running promtool.") from None
    print(json.dumps({"result": "PASS", "cases": cases}, indent=2))


if __name__ == "__main__":
    main()
