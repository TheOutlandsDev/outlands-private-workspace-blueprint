# K3s Stateful Failback Resync Verification Drill

Rehearse applying the missing tail of a fictional journal before failback.
This follows the [Failback Data Reconciliation Preview](../k3s-stateful-failback-data-reconciliation-preview/README.md),
which identifies missing or divergent entries.

The [fixture](seed.json) pins the active writer, volume, lineage, generation,
and acknowledged journal through update 44. The returning replica must match
its expected identity and have a recorded write fence. Each case creates a
fresh disposable SQLite journal. The replay checks the anchor and applies
missing entries in one transaction, matching existing entries by sequence
and value. After each case it reopens the database read-only, checks integrity
and exact contents, then removes its temporary directory.

| Seeded case | Expected decision |
| --- | --- |
| Apply the tail and retry | `pass`. Updates 43 and 44 commit once. Reopening and retrying commits zero rows. |
| Active checkpoint advances | `hold`. The observed source differs from the pinned plan. The returning journal stays at update 42. |
| The returning journal has conflicting update 44 | `blocked`. Update 43 is staged before the conflict is detected. Rollback keeps the original rows and leaves update 43 absent. |

The only database writes go to the disposable SQLite journal. Keep real
volume identities, journal entries, and restore records private.

## Run offline

Use Linux with Python 3.10+, its SQLite module, and `unshare` user and
network namespace support. Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-stateful-failback-resync-verification-drill/replay.py
```

Expect `"result": "PASS"`, unchanged fixture hashes, and
`"cleanup_verified": true`. The live restore, live storage write, and cluster
write counters are all zero.
