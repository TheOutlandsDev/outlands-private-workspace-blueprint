# K3s Stateful Failover Data Continuity Drill

Review whether a fictional replacement writer retained its restored checkpoint
and its first acknowledged update after restarting. This follows the
[Single-Writer Handoff and Rollback replay](../k3s-single-writer-handoff-rollback/README.md).

The [fixture](seed.json) describes a fictional controller, two workers,
and one volume. Restore, acknowledgment, restart, and readback evidence
must identify the expected observer, handoff, replacement worker, workload,
and volume. Restore and acknowledgment refer to the replacement Pod before
restart. Restart connects the before and after Pod identities, and readback
must come from the latter. All observations must be at or after failover,
at or before review, and at most 60 seconds old. Restore comes at or before
acknowledgment, acknowledgment precedes restart, and readback follows restart.

| Seeded case | Expected decision |
| --- | --- |
| Acknowledged update survives restart | `pass`. The replacement restores checkpoint 42, acknowledges update 43, and reads back both after restart. |
| Acknowledged update is lost | `blocked`. The replacement acknowledges update 43, but readback shows checkpoint 42 as the latest record. |
| Readback belongs to the former writer | `hold`. The observed data cannot establish what the replacement retained. |

The replay compares the recorded sequence and fictional values. It reads
the bundled fixture and reports an advisory outcome. Keep real storage IDs,
workload names, checkpoints, and backup records private.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-stateful-failover-data-continuity-drill/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"live_storage_operations": 0`, and `"cluster_writes": 0`.
