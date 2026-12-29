# K3s Recovery Point Retention Guard Preview

Review a proposed recovery point removal after a fictional
[backup promotion](../k3s-scheduled-backup-recovery-point-promotion-preview/README.md).
The [catalog](catalog.json) records the current default, artifact identities,
and placement across two fictional workers. The [fixture](seed.json) supplies
the fixed review clock, removal proposals, and restore receipts.

The guard checks the catalog's scope, revision, completeness, and freshness
before considering the proposed removal set. The current default must remain
and have a fresh restore receipt. At least one remaining recovery point on a
different worker must also have a fresh receipt for its recorded store,
artifact, digest, and checkpoint. A different store on the same worker does
not qualify. Receipt age is inclusive at the configured limit.

| Seeded case | Expected decision |
| --- | --- |
| Propose removing an obsolete point while a verified fallback remains | `pass`. The removal is eligible for review. |
| The remaining fallback's restore receipt is one tick past the freshness limit | `hold`. Refresh the fallback's restore evidence before reviewing removal. |
| Propose removing the only independently stored fallback | `blocked`. No recovery point on a different worker would remain. |

The preview prints decisions and does not apply the removal set. No recovery
point is deleted, pruned, or restored. Keep real catalogs, storage locations,
backup artifacts, and receipts private.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-recovery-point-retention-guard-preview/replay.py
```

Expect `"result": "PASS"`, unchanged fixture and catalog hashes, and zero
deletions, prunes, restores, catalog changes, or writes.
