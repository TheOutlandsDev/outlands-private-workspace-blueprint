# Offline Data Import & Migration Workbench replay

Exercise the public Workbench CLI with its pinned fictional CSV and JSONL inputs.
The replay checks the preview and independently reads the resulting SQLite store.

[![OUTLANDS Data Import & Migration Workbench showing the reviewed import, both refused imports, and verified source provenance](../../assets/import-migration-workbench-branded.jpg)](../../assets/import-migration-workbench-branded.jpg)

*Seven fictional rows produce three stored records. One record traces back
to two lines in the same source file. The repeat and conflicting-key imports are refused.*

| Seeded case | Expected result |
| --- | --- |
| Reviewed import | Seven source rows yield three normalized records, two identical duplicates and two rejected rows. SQLite preserves five accepted source locations with their original hashes and line spans, and both rejection codes with their source locations. |
| Exact repeat | A fresh preview of the same sources has the same fingerprint. Import exits 2 with `EXACT_PLAN_ALREADY_IMPORTED`, leaving the original ledger and single store unchanged. |
| Conflicting key | A fresh workspace previews two values for `sample-a` across three source locations. Import exits 2 with `CONFLICTING_KEYS_REQUIRE_NEW_PLAN`, leaving the ledger unchanged with zero registered imports and zero store directories. |

## Prepare the pinned public CLI

Use Linux with Python 3.12, `curl`, and `unshare` with user and network namespace
support. Preparation downloads the public [MIT Workbench source and fictional
fixtures][source]. The replay checks the lengths and SHA-256 hashes of all 17
files before execution and again afterward.

```sh
workbench_dir="$(mktemp -d)"
mkdir -p "$workbench_dir/examples" "$workbench_dir/migration/vendor"
workbench_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/import-migration-workbench'
for file in LICENSE workbench.py examples/contract.json examples/orders.csv \
  examples/supplement.jsonl examples/conflicts.jsonl examples/preview-request.json \
  migration/__init__.py migration/application.py migration/contracts.py \
  migration/destination.py migration/engine.py migration/journal.py \
  migration/runtime.py migration/schema.sql migration/vendor/__init__.py \
  migration/vendor/store_io.py; do
  curl -q --fail --silent --show-error --location \
    --output "$workbench_dir/$file" "$workbench_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use a writable temporary directory outside Git for the disposable workspaces.
The command creates a separate network namespace.

```sh
TMPDIR=/dev/shm unshare --user --map-root-user --net \
  python3 -I -B examples/import-migration-workbench-replay/replay.py \
  --workbench-dir "$workbench_dir"
```

Expect `"result": "PASS"`. The repeat shares the reviewed import's workspace
so it can check the existing index. The conflict uses its own empty index.
Both disposable workspaces are removed on exit. The prepared public files stay
in `workbench_dir`. Use the pinned fictional fixtures for shared replays.

[source]: https://github.com/TheOutlandsDev/outlands-public-tools/tree/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/import-migration-workbench
