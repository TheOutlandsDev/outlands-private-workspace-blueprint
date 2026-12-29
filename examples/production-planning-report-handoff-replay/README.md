# Production Planning Report Handoff replay

Create fictional bundles in the Production Planning report format and attach
them through the pinned Operations Analytics Workbench CLI. The replay tests the
receiving CLI with generated fixtures. It stores the source project's identity,
fictional revision, manifest SHA-256 and quantity totals in a new analytics
revision. The attachment records the upstream quantities as declared.

[![OUTLANDS Production Planning Report Handoff showing an accepted 100-unit report and both refusal cases](../../assets/production-planning-report-handoff-branded.jpg)](../../assets/production-planning-report-handoff-branded.jpg)

*The valid report reconciles 100 units and creates one Analytics revision.
Both refusals preserve the saved revision, report attachment, and SQLite bytes.*

| Seeded case | Expected result |
| --- | --- |
| Valid report | 100 units of remaining demand equals 20 dock-allocated, 60 covered and 20 uncovered. One new analytics revision stores the report reference. |
| Changed CSV | Changing a quantity after writing the manifest preserves the CSV byte length and changes its SHA-256. The import returns `PLANNING_REPORT_BYTES_CHANGED`. |
| Inconsistent totals | A fresh bundle has matching manifest hashes but reports 20 dock-allocated, 60 covered and 19 uncovered against 100 remaining. The import returns `PLANNING_CONSERVATION`. |

Both rejected imports preserve the saved revision, attached report and SQLite
bytes. The fixtures represent fictional products, orders and quantities.

## Run offline

Use Linux with Python 3.12, `curl` and `unshare` with user and network namespace
support. Follow [Prepare the pinned public CLI](../operations-analytics-workbench-replay/README.md#prepare-the-pinned-public-cli)
to set `workbench_dir` before going offline. The replay verifies the same 18
pinned Workbench files and uses the same CLI runner as the inventory example.

From the Blueprint root:

```sh
TMPDIR=/dev/shm unshare --user --map-root-user --net \
  python3 -I -B examples/production-planning-report-handoff-replay/replay.py \
  --workbench-dir "$workbench_dir"
```

Expect `"result": "PASS"`. The replay checks hashes of the committed fixture
and generated inputs, verifies the exact SQLite revision chain, and removes
its disposable workspace. The prepared public CLI stays in `workbench_dir`.
