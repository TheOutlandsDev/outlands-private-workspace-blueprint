# Offline Backup & Recovery Workbench replay

Run the public Workbench CLI on one fictional file tree. The replay creates a
fresh SQLite workspace for each case and deletes all three workspaces on exit.

[![OUTLANDS Offline Backup & Recovery Workbench showing both verified restores and the wrong-manifest refusal](../../assets/backup-recovery-workbench-branded.jpg)](../../assets/backup-recovery-workbench-branded.jpg)

*Both restores recover three fictional files totaling 42 bytes. The copied
snapshot restores with zero registered snapshots in the new index. A wrong
manifest hash produces one failed job and no restore directory.*

| Seeded case | Expected result |
| --- | --- |
| Registered restore | Snapshot and restore three files totaling 42 bytes. Their SHA-256 hashes match. The empty directory is preserved and the cache subtree is excluded. |
| Restore from a verified copy | Copy the snapshot package into a new workspace with an empty index. Restore with the manifest hash retained separately from the copy. The restored payload matches and the index still has zero registered snapshots. |
| Wrong manifest hash | Exit 2 with `SNAPSHOT_MANIFEST_HASH_MISMATCH`. Record one failed job and create no restore directory. |

## Prepare the public CLI

Use Linux with Python 3.12, `curl`, and `unshare` with user and network namespace
support. Preparation downloads the required files from the pinned [MIT Workbench
source][source]. The replay checks all 12 file lengths and SHA-256 hashes before
running the CLI. The public sample tree is required for initialization.

```sh
workbench_dir="$(mktemp -d)"
mkdir -p "$workbench_dir/examples" "$workbench_dir/recovery/vendor"
workbench_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/backup-recovery-workbench'
for file in LICENSE workbench.py examples/sample-tree.json recovery/__init__.py recovery/application.py \
  recovery/contracts.py recovery/filesystem.py recovery/journal.py \
  recovery/runtime.py recovery/schema.sql recovery/vendor/__init__.py \
  recovery/vendor/store_io.py; do
  curl -q --fail --silent --show-error --location \
    --output "$workbench_dir/$file" "$workbench_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

The CLI requires a writable temporary directory outside a Git checkout. The
command runs in a separate Linux network namespace.

```sh
TMPDIR=/dev/shm unshare --user --map-root-user --net \
  python3 -I -B examples/backup-recovery-workbench-replay/replay.py \
  --workbench-dir "$workbench_dir"
```

Expect `"result": "PASS"`. The replay verifies the manifest against the seeded
inventory, checks the snapshot commit marker and both restore receipts, and
checks that the fixture, source tree, and snapshot packages stay unchanged.
The prepared public CLI files stay in `workbench_dir`.

For a real drill, keep a reviewed manifest hash in a separate trusted record
before copying the package. This replay uses plain fictional files and tests
restore integrity. Use the [GnuPG backup recovery replay](../gpg-backup-recovery/README.md) for key handling.

[source]: https://github.com/TheOutlandsDev/outlands-public-tools/tree/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/backup-recovery-workbench
