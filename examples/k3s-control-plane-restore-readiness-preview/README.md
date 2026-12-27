# K3s Control Plane Restore Readiness Preview

Rehearse recovery of a fictional control plane and two workers. The replay
checks the SHA-256 of a [logical JSON inventory backup](inventory-backup.json)
before restoring it into disposable SQLite. It reopens the database read-only,
checks SQLite integrity and the exact fleet inventory, then evaluates worker
observations against the [fixed clock and recovery time](seed.json).

| Seeded case | Expected result |
| --- | --- |
| Backup, inventory, and workers verified | `ready_for_review`. SQLite restores three exact inventory rows and both workers have fresh post-restore Ready evidence for the restored fleet. |
| Backup bytes altered | `rejected`. An in-memory corruption changes the hash. The replay creates no SQLite database for this case. |
| Restored inventory, incomplete worker evidence | `hold`. The inventory restores correctly. The job worker's last observation is within 60 seconds of the fixed clock but predates the restore. |

Worker evidence must be newer than the recorded restore time and at most
60 seconds old. The preview uses a fictional inventory in place of a K3s
datastore and makes advisory decisions only. For API recovery without a restore,
see the [Control Plane Outage and Recovery Preview](../k3s-control-plane-outage-recovery-preview/README.md).

## Run offline

Use Linux, Python 3.10+ with SQLite support, and `unshare` with user and network
namespace support. From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-control-plane-restore-readiness-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hashes_unchanged": true`,
`"scratch_cleanup": true`, and `"cluster_writes": 0`. Keep real backups, fleet
identities, and recovery credentials private.
