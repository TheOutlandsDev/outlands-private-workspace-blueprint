# K3s Stateful Failback Data Reconciliation Preview

Compare two fictional journal captures before considering a handoff back to
a returning worker. This follows the
[Stateful Recovery Time Acceptance Drill](../k3s-stateful-recovery-time-acceptance-drill/README.md),
which checks when a client could read from the replacement.

The [fixture](seed.json) supplies one observer, two worker volumes, a shared
checkpoint anchor, and the latest acknowledged sequence. Both captures must
be complete, name the same review, workload, and lineage, and identify their
expected replica and volume. Captures must be within the review window and
at most 60 seconds old. The returning worker needs recorded write fencing.
Each journal must have a contiguous sequence from the shared anchor, and the
active journal must end at the acknowledged sequence.

| Seeded case | Expected decision |
| --- | --- |
| Both journals match through update 43 | `pass`. The returning journal is ready for handoff review while the worker remains fenced. |
| The returning journal ends at update 42 | `hold`. Its matching prefix lacks acknowledged update 43 and needs resync. |
| Update 43 has different contents | `blocked`. The report identifies the first divergent sequence. |

A returning journal with entries beyond the acknowledged active sequence also
blocks the decision. This replay reports evidence for operator review. Keep
real journals, checkpoints, and volume identities private.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-stateful-failback-data-reconciliation-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`, and zero for
`live_restores`, `storage_writes`, and `cluster_writes`.
