# Seeded backup recovery drill

Run source preflight, a disposable SQLite backup and restore, receipt checking,
and Prometheus alert assertions in one offline command. The ledger, service
labels and timestamps are fictional.

## Run offline

Use Linux, Python 3.10 or later with SQLite support, `unshare` with user and
network namespaces, and a trusted `promtool` binary. From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/seeded-backup-recovery-drill/replay.py --promtool "$(command -v promtool)"
```

| Seeded case | Expected result |
| --- | --- |
| Fresh backup, verified restore | Preflight allows an 8-hour-old backup. The restore returns all three rows totaling 42 and the receipt matches. No alert fires. |
| Newer backup blocked | The simulated export mount differs from the expected mount, so the recent attempt creates no archive. The 25-hour-old backup restores all three rows and its receipt matches. Only `CopperOrchardBackupStale` fires. |
| Restore receipt points to a different artifact | The fresh backup restores all three rows and passes integrity and digest checks. The drill submits a receipt with a different artifact ID. Only `CopperOrchardRestoreUnverified` fires. |

## What the command checks

The [seed](seed.json) fixes the cases and expected results. The drill uses the
[backup source preflight](../backup-source-preflight/README.md) with its
fictional mount records and a temporary SQLite export. It captures the database
using the [SQLite online backup helper](../sqlite-wal-backup-consistency/README.md),
restores to a different temporary file, and compares the exact rows and digest.

The [receipt evaluator](../backup-freshness-restore-evidence/README.md) scores
the captured backup and restore evidence at the seeded clock. The resulting
status becomes an input to the
[existing Prometheus rules](../backup-readiness-alerting/README.md). The test
asserts the complete firing alert set using
[`promtool` rule testing](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/).
Metric labels carry only the fictional service and state. The command creates
no real mounts and starts no services. Scratch databases and generated tests
are removed when it exits.
