# Backup readiness alerting replay

Turn the [fictional Copper Orchard backup and restore receipts](../backup-freshness-restore-evidence/README.md)
into status metrics and check which Prometheus alerts fire.

## Run offline

Use Linux, Python 3.10 or later, `unshare` with user and network namespaces,
and a trusted `promtool` binary. This replay was verified with
[promtool from Prometheus 3.17.0](https://github.com/prometheus/prometheus/releases/tag/v3.17.0).
From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/backup-readiness-alerting/replay.py --promtool "$(command -v promtool)"
```

| Case | Expected firing alerts |
| --- | --- |
| Fresh backup with a matching restore | None. The usable backup is 8 hours old. |
| Stale backup after a recent zero-byte run | Only `CopperOrchardBackupStale`. The newest usable backup is 25 hours old. |
| Fresh backup with conflicting restore receipts | Only `CopperOrchardRestoreUnverified`. The 4-hour-old backup has no matching restore receipt. |

## How it works

The replay calls the existing receipt evaluator at the seed's fixed time and
uses its 24-hour freshness limit. Each test turns the resulting state into a
gauge of `1` with only the fictional service and state labels. Backup IDs,
digests, and receipt fields stay out of the metric and generated test file.

The replay writes that metric and its expected firing series into a temporary
[Prometheus rule test](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/).
It checks the [rules](rules.yml) and verifies the complete firing alert set after
one minute of fixture time. The test covers these three receipt states and runs
without starting Prometheus or Alertmanager.
