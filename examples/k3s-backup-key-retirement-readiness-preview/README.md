# K3s Backup Key Retirement Readiness Preview

Review whether the default and independent fallback would remain restorable
after a fictional key version is retired. The
[Recovery Point Retention Guard Preview](../k3s-recovery-point-retention-guard-preview/README.md)
checks that both points would survive a removal proposal. This preview checks
that both points have restore evidence under versions that will remain
available.

The [fixture](seed.json) supplies a fixed review clock, two fictional workers,
a complete copy inventory, and synthetic version labels. A qualifying restore
receipt must match the recovery point, precise copy, artifact digest,
checkpoint, worker, store, and retained key version. It must be fresh and
recorded at or after the copy and the rotation.

| Seeded case | Expected decision |
| --- | --- |
| Both required points have matching restore evidence under a retained version | `pass`. The retirement proposal is ready for review. |
| The replacement fallback copy has no matching restore receipt | `hold`. A receipt for the original copy cannot verify the replacement. |
| The only independent fallback still depends on the retiring version | `blocked`. Retiring that version would leave the fallback without a usable copy. |

The preview is an advisory comparison of fictional metadata. It does not
read key material, change keys, run restores, or alter storage or the catalog.
Keep actual key references, receipts, and backup data private.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-backup-key-retirement-readiness-preview/replay.py
```

Expect `"result": "PASS"`, unchanged fixture hashes, and zero key reads, key
changes, restores, catalog changes, or writes.
