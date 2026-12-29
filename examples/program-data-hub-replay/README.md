# Program Data Hub replay

Run the public Program Data Hub CLI with fictional inputs. Each case creates a
fresh SQLite database. The replay uses SQLite FTS5 for search and checks the
stored rows and provenance independently.

[![OUTLANDS Program Data Hub evidence showing one highlighted calibration result](../../assets/program-data-hub-calibration-branded.jpg)](../../assets/program-data-hub-calibration-branded.jpg)

*The fictional observatory note returned one highlighted `calibration` result.
The second import reused the first asset.*

| Seeded case | Expected result |
| --- | --- |
| Document search and retry | Import the observatory note twice. Search for `calibration` returns one highlighted hit and the retry reuses the original asset. |
| SQL export provenance | Two JSONL rows retain their record keys and hashes. Both link to one imported execution, its recorded query version, and the export's source hash. The SQL file is stored as query text. |
| Failed dataset rollback | The CSV's requested key column is missing. Exit 2 and retain one failed attempt with two rows read and zero assets, datasets, or rows saved. |

## Prepare the pinned public CLI

Use Linux with Python 3.12, SQLite FTS5 support, `curl`, and `unshare` with user
and network namespace support. Preparation downloads the required files from
the [public Program Data Hub source][source]. The replay checks all 21 file
lengths and SHA-256 hashes before and after execution.

```sh
hub_dir="$(mktemp -d)"
hub_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/program-data-hub'
for file in LICENSE \
  program_data/__init__.py program_data/__main__.py program_data/cli.py \
  program_data/config.py program_data/database.py program_data/mes_policy.py \
  program_data/ingest/__init__.py program_data/ingest/common.py program_data/ingest/datasets.py \
  program_data/ingest/documents.py program_data/ingest/metrics.py program_data/ingest/sql_exports.py \
  program_data/ingest/tabular.py program_data/migrations/__init__.py \
  program_data/migrations/001_initial.sql program_data/migrations/002_sql_snapshot_identity.sql \
  tests/fixtures/sample_dataset.csv tests/fixtures/sample_document.md \
  tests/fixtures/sample_query.sql tests/fixtures/sample_sql_export.jsonl; do
  mkdir -p "$(dirname "$hub_dir/$file")"
  curl -q --fail --silent --show-error --location \
    --output "$hub_dir/$file" "$hub_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

The command creates a separate network namespace for the replay.

```sh
TMPDIR=/dev/shm unshare --user --map-root-user --net \
  python3 -I -B examples/program-data-hub-replay/replay.py \
  --hub-dir "$hub_dir"
```

Expect `"result": "PASS"`. The replay checks SQLite integrity and foreign keys
for all three databases. The fixture hashes stay unchanged, and the staged
program and databases are removed on exit. The prepared public files stay in
`hub_dir`.

[source]: https://github.com/TheOutlandsDev/outlands-public-tools/tree/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/program-data-hub
