# K3s Scheduled Backup Recovery Point Promotion Preview

Review whether the first scheduled backup after a fictional writer handoff
should become the default recovery point. The
[First Scheduled Backup Run Verification Preview](../k3s-first-scheduled-backup-run-verification-preview/README.md)
checks the scheduled completion. This preview also requires matching evidence
that the artifact was copied off the source worker and restored from that copy.

The [fixture](seed.json) fixes the controller, workload, scheduled run, writer,
volume, generation, checkpoint, and review time. The copy and restore receipts
must match the scheduled artifact ID, byte count, SHA-256, and checkpoint.
The restore must name the verified copy and identify that copy's location as
the place it actually read from. The copy receipt must show completion at or after the
run finished. The restore must finish at or after copy completion and by review.

| Seeded case | Expected decision |
| --- | --- |
| Restore reads the verified off-worker copy | `pass`. Recommend the newer recovery point for operator review. |
| Off-worker copy is verified but no restore receipt is present | `hold`. Recommend retaining the previous default. |
| Restore succeeded from the writer's local store | `blocked`. Recommend retaining the previous default even when artifact identifiers and bytes match the copy receipt. |

The preview compares fictional receipts and leaves the catalog unchanged.
It starts no copies or restores, deletes no recovery points, and writes no
files or cluster state. Keep real receipts, locations, and backup data private.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-scheduled-backup-recovery-point-promotion-preview/replay.py
```

Expect `"result": "PASS"`, unchanged fixture hashes, and zero copies, restores,
catalog changes, deletions, or live writes.
