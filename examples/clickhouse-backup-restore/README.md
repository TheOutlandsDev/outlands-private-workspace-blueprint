# ClickHouse backup and restore replay

Create native ClickHouse backups of six fictional telemetry rows and restore
them into a fresh instance. The replay checks both the native operation status
and the expected rows.

## Run the seeded cases

Use Python 3.10 or later, Linux x86-64 Docker Engine, access to its local
socket, and this cached ClickHouse image:

```text
clickhouse/clickhouse-server:26.7-alpine@sha256:2a36c138b8ed843fad95cf41e67df74bdfb6f1b5d7cedded62884b90add251db
```

Obtain the image separately if it is missing. This replay uses the same image
pin as [retrieval and telemetry](../retrieval-telemetry/README.md). From the
Blueprint root, run this command.

```sh
python3 -I -B examples/clickhouse-backup-restore/replay.py
```

The containers run with networking disabled, no published ports, and pulls
disabled. SQL runs inside each disposable container. The replay prints JSON,
exits nonzero on unexpected results, and verifies cleanup of its own containers
and volumes.

| Seeded case | Native result | Data check |
| --- | --- | --- |
| Complete restore | `BACKUP_CREATED`, then `RESTORED` | Both partitions, all six rows, and a sum of 21 match. |
| Incomplete backup | `BACKUP_CREATED`, then `RESTORED` | Only partition 1 returns, with three rows and a sum of 6. The replay reports `HOLD`. |
| Occupied target | `RESTORE_FAILED` | The default restore rejects a nonempty destination table. Its sentinel remains the only row. |

## How it works

The [seed](seed.json) fixes the source rows, expected results, and sentinel.
The source uses a dedicated archive volume and the
[backup path configuration](backup-config.xml). Before the target starts, the
source is removed. The target uses fresh database storage and mounts the
archive volume read-only. It checks the archives against the source SHA-256
hashes before restoring them.

The replay checks the operation ID in `system.backups` on the instance that
ran it. It reads the complete ordered set of restored rows to verify coverage.
The occupied-target case checks the native refusal and compares the sentinel
before and after the restore attempt. See the
[ClickHouse backup and restore guide](https://clickhouse.com/docs/concepts/features/backup-restore/overview)
and [system.backups reference](https://clickhouse.com/docs/reference/system-tables/backups).
