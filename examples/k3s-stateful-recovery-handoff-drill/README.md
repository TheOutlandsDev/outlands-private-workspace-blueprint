# K3s Stateful Recovery Handoff Drill

Review the receipts from one fictional recovery before handing it back to the
operator. This drill connects
[recovery-point selection](../k3s-stateful-recovery-point-selection-preview/README.md),
[failover readback](../k3s-stateful-recovery-time-acceptance-drill/README.md),
[resync](../k3s-stateful-failback-resync-verification-drill/README.md),
[cutover](../k3s-stateful-failback-cutover-acceptance-drill/README.md), and
[post-failback backup verification](../k3s-stateful-post-failback-backup-verification-drill/README.md).

The [fixture](seed.json) uses a fixed clock, one fictional controller, and two
fictional workers. The verifier checks that each receipt belongs to the same
recovery, workload and lineage, names the expected writer, volume and generation,
and follows the preceding receipt within the review window. It checks the
failover readback deadline and confirms that the restore names the backup made
after cutover and covers the first acknowledged write.

| Seeded case | Expected decision |
| --- | --- |
| All receipts match | `pass`. The recovery is ready for operator review. |
| Restore receipt belongs to a different recovery | `hold`. The receipt does not support this handoff. |
| Restored journal ends at update 44 after cutover acknowledged update 45 | `blocked`. The backup did not recover the accepted update. |

The replay reads recorded evidence and prints an advisory report. It performs no
incident closure, cutover, backup, restore, or cluster write. Keep actual
receipts, identities, backup records, and credentials private.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-stateful-recovery-handoff-drill/replay.py
```

Expect `"result": "PASS"`, unchanged fixture hashes, and zero live operations.
