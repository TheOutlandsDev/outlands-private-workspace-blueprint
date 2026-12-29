# Process Performance and Cycle Time replay

Use the public Operations Analytics & Scenario Workbench CLI to evaluate fictional
measurements for one assembly cell. The seeded run has 480 planned minutes,
360 running minutes, 120 minutes of downtime, and 135 good units out of 150.
At an ideal cycle time of 2 minutes per unit, overall equipment effectiveness (OEE)
is `2 × 135 ÷ 480 = 56.25%`.

[![OUTLANDS Process Performance and Cycle Time showing 56.25% OEE, cycle statistics, and the refused inconsistent run](../../assets/process-performance-cycle-time-branded.jpg)](../../assets/process-performance-cycle-time-branded.jpg)

*Both valid runs return 56.25% OEE. Only the complete run has cycle samples.
The inconsistent run leaves both saved plans and the SQLite bytes unchanged.*

| Seeded case | Expected result |
| --- | --- |
| Complete run | OEE is 56.25%. Samples of 8, 2, 5 and 3 minutes give a 4-minute median and a 7.1-minute 90th percentile using linear interpolation. |
| No cycle samples | OEE stays at 56.25%, the sample count is zero, and both cycle statistics are `null`. |
| Inconsistent run time | 360 running minutes plus 110 minutes of downtime disagree with 480 planned minutes. The CLI exits with status 2 and `PROCESS_TIME_PARTITION_INVALID`, and preserves both saved plans and the SQLite bytes. |

## Run offline

Use Linux with Python 3.12, `curl` and `unshare` with user and network namespace
support. Follow [Prepare the pinned public CLI](../operations-analytics-workbench-replay/README.md#prepare-the-pinned-public-cli)
to set `workbench_dir` before going offline. The replay verifies all 18 pinned
Workbench files and uses the same CLI runner as the inventory example.

From the Blueprint root:

```sh
TMPDIR=/dev/shm unshare --user --map-root-user --net \
  python3 -I -B examples/process-performance-cycle-time-replay/replay.py \
  --workbench-dir "$workbench_dir"
```

Expect `"result": "PASS"`. The replay checks both saved revisions, the unchanged
SQLite database after rejection, the fixture hashes, and removal of the
disposable workspace. The prepared public CLI stays in `workbench_dir`. Use
only fictional equipment, run counts, timings, and cycle samples.
