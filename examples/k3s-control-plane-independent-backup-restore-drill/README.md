# K3s Control-Plane-Independent Backup Restore Drill

Rehearse a workload restore when a fictional control plane and its original
backup source worker are unavailable. This follows the
[Backup Key Retirement Readiness Preview](../k3s-backup-key-retirement-readiness-preview/README.md),
which reviews restore receipts. The drill uses a portable journal copy from
a fictional surviving worker and a manifest that was kept on a separate
recovery host. No cluster connection or key material is required for the
fictional inputs.

The [seed](seed.json) fixes the review clock and expected journal. Before
opening SQLite, the drill compares the portable archive's length and SHA-256
against the manifest, then checks the workload lineage, checkpoint, and exact
rows against the recovery plan. The accepted case restores into a fresh
temporary database. A read-only connection verifies integrity and reads the
journal back, then the drill removes the scratch directory.

| Seeded case | Expected decision |
| --- | --- |
| Surviving copy matches the independent manifest and workload | `pass`. Restore four rows through checkpoint 45. |
| Copy is present but the independent manifest is missing | `hold`. Create no restore database. |
| Backup and manifest agree for a different workload lineage | `blocked`. Create no restore database even though the bytes match the manifest. |

The outage and storage locations are fictional. The logical backup stands in
for workload data. Keep actual workload backups, manifests, and key material
private.

## Run offline

Use Linux with Python 3.10+, Python's SQLite module, and `unshare` user and
network namespace support. Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-control-plane-independent-backup-restore-drill/replay.py
```

Expect `"result": "PASS"`, one cleaned-up scratch restore, unchanged fixtures,
and zero live API calls, key reads, restores, or writes.
