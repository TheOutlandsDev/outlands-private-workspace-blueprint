# K3s Stateful Recovery Point Selection Preview

Choose a recovery point for a fictional stateful workload after worker loss.
This complements the
[Stateful Failover Data Continuity Drill](../k3s-stateful-failover-data-continuity-drill/README.md),
which checks whether an acknowledged update survives restart.

The [fixture](seed.json) supplies a controller, two workers, a source volume,
a replacement volume, and a five-minute recovery-point objective. A complete
inventory from the expected observer must be current at review. Snapshot
evidence must name the expected source, and its checkpoint time must precede
or equal snapshot capture, which must be at or before failover.

The newest candidate is the one covering writes through the latest checkpoint
time. Snapshot capture time can differ from the checkpoint time. The candidate
must have one matching restore receipt for the expected lineage, checkpoint,
and replacement. Ambiguous or unverified evidence holds the decision.
The recovery gap measures the seconds from the verified checkpoint to failover.

| Seeded case | Expected decision |
| --- | --- |
| Verified point at the five-minute limit | `pass`. A snapshot captured earlier covers writes through a newer checkpoint, exactly 300 seconds before failover. |
| Newest verified point is six minutes old | `blocked`. The complete inventory supports a verified recovery gap of 360 seconds. |
| Newer candidate lacks matching restore evidence | `hold`. The restore receipt names another lineage, so the candidate stays unverified. |

The replay evaluates fictional receipts. Keep real backup, workload, and
volume records private.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-stateful-recovery-point-selection-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"live_restores": 0`, and `"cluster_writes": 0`.
