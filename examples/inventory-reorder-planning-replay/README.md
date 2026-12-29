# Inventory Reorder Planning replay

Use the Operations Analytics & Scenario Workbench CLI to replay three fictional
stock counts against a fixed snapshot. Inventory position is on-hand stock minus
allocations, plus confirmed inbound units. The seeded assumptions are 10 units
per day, three lead days, two review days and five safety units. They give a
reorder point of 35 and a target of 55.

[![OUTLANDS Inventory Reorder Planning showing zero units above the reorder point, a 24-unit proposal at the point, and an invalid count refusal](../../assets/inventory-reorder-planning-branded.jpg)](../../assets/inventory-reorder-planning-branded.jpg)

*Moving from position 36 to 35 changes the proposal from zero to 24 units.
The invalid count leaves both saved plans and the SQLite bytes unchanged.*

| Seeded case | Expected result |
| --- | --- |
| Above the reorder point | Position 36 proposes 0 units. |
| Exactly at the reorder point | Position 35 triggers a proposal. The 20-unit gap to target rounds up to 24 in multiples of 12. The proposal carries no purchase authorization. |
| Allocations exceed on-hand stock | The CLI exits with status 2 and `STOCK_OBSERVATION_INVALID`. It produces no proposal and leaves both saved plans and the SQLite bytes unchanged. |

## Run offline

Use Linux with Python 3.12, `curl` and `unshare` with user and network namespace
support. Follow [Prepare the pinned public CLI](../operations-analytics-workbench-replay/README.md#prepare-the-pinned-public-cli)
to set `workbench_dir` before going offline. The replay uses the same 18-file
Workbench pin and checks each file before and after the run.

From the Blueprint root:

```sh
TMPDIR=/dev/shm unshare --user --map-root-user --net \
  python3 -I -B examples/inventory-reorder-planning-replay/replay.py \
  --workbench-dir "$workbench_dir"
```

Expect `"result": "PASS"`. The replay checks both saved revisions, the rejection
and unchanged SQLite state, the fixture hashes, and removal of the disposable
workspace. The prepared public CLI stays in `workbench_dir`. Keep real stock
records, supplier details and purchasing credentials outside the example.
