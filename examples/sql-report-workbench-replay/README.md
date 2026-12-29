# Offline SQL & Report Workbench replay

Run the public Workbench CLI on a fictional dataset materialized into a fresh
SQLite snapshot. The replay checks ordered query results, bound parameters,
saved result evidence, and report field mappings.

[![OUTLANDS SQL & Report Workbench showing the baseline query, bound filter, and report field validation](../../assets/sql-report-workbench-branded.jpg)](../../assets/sql-report-workbench-branded.jpg)

*On the same fictional snapshot, raising the minimum from 0 to 4 changes
alpha's total from 8 to 5. The renamed report field fails validation.*

| Seeded case | Expected result |
| --- | --- |
| Baseline query | With `minimum = 0`, the exact ordered results are alpha 8 and beta 11. |
| Bound filter | With `minimum = 4`, the same query revision and snapshot return alpha 5 and beta 11. |
| Report fields | The pinned field mapping returns `valid: true`. Renaming only the quantity mapping in a separate copy returns `valid: false` while the inspected query columns remain the same. |

## Prepare the pinned public CLI

Use Linux with Python 3.12, `curl`, and `unshare` with user and network namespace
support. Preparation downloads the [public Workbench source and fictional
fixtures][source]. The replay checks all 18 file lengths and SHA-256 hashes
before and after execution.

```sh
workbench_dir="$(mktemp -d)"
workbench_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/sql-report-workbench'
for file in LICENSE workbench.py query_worker.py \
  examples/sample-dataset.json examples/sample-query.json examples/sample-report.xml \
  sql_report/__init__.py sql_report/application.py sql_report/contracts.py \
  sql_report/engine.py sql_report/jobs.py sql_report/preflight.py sql_report/report_xml.py \
  sql_report/runtime.py sql_report/schema.sql sql_report/snapshots.py \
  sql_report/vendor/__init__.py sql_report/vendor/store_io.py; do
  mkdir -p "$(dirname "$workbench_dir/$file")"
  curl -q --fail --silent --show-error --location \
    --output "$workbench_dir/$file" "$workbench_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use writable temporary storage outside Git for the disposable workspace. The
command creates a separate network namespace.

```sh
TMPDIR=/dev/shm unshare --user --map-root-user --net \
  python3 -I -B examples/sql-report-workbench-replay/replay.py \
  --workbench-dir "$workbench_dir"
```

Expect `"result": "PASS"`. The replay checks the snapshot's registered SHA-256
against its actual bytes before and after the work, independently reads the
seeded snapshot rows, and verifies that every result references the same
snapshot. Report validation inspects fields without rendering a report.
The workspace and both disposable SQLite files are removed on exit. The
prepared public files stay in `workbench_dir`.

[source]: https://github.com/TheOutlandsDev/outlands-public-tools/tree/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/sql-report-workbench
