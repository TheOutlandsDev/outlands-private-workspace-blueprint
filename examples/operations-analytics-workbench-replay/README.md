# Operations Analytics & Scenario Workbench replay

Run the public Workbench CLI with a fictional scenario and completion-event
batch in a disposable SQLite workspace. The replay reads saved plans and the
event ledger to check the exact results.

[![OUTLANDS Operations Analytics advisory dispatch showing ready, blocked, and held work](../../assets/operations-analytics-dispatch-branded.jpg)](../../assets/operations-analytics-dispatch-branded.jpg)

*The fictional advisory ranking places `ready-a` ahead of `ready-b`. It shows
the missing prerequisites and downstream capacity for `blocked-b` and the
active hold on `held-a`.*

| Seeded case | Expected result |
| --- | --- |
| Capacity | The scenario has 336 productive minutes per person and yields 201 whole units of capacity. The minimum staffing estimate under these assumptions is three people. |
| Dispatch | `ready-a` ranks ahead of `ready-b`. `blocked-b` has incomplete prerequisites and no downstream capacity. `held-a` is on an active hold. The ranking is advisory. |
| Completion reconciliation | The initial window contains 25 completed units. One new event raises the total to 33. The repeated event batch adds zero events and zero revisions, and revision 1 still returns 25. |

## Prepare the pinned public CLI

Use Linux with Python 3.12, `curl`, and `unshare` with user and network namespace
support. Preparation downloads the required files from the [public Workbench
source][source]. The replay checks all 18 file lengths and SHA-256 hashes before
and after execution.

```sh
workbench_dir="$(mktemp -d)"
workbench_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/operations-analytics-workbench'
for file in LICENSE workbench.py examples/sample-events.json examples/sample-scenario.json \
  operations_analytics/__init__.py operations_analytics/application.py operations_analytics/contracts.py \
  operations_analytics/planning_report.py operations_analytics/runtime.py operations_analytics/schema.sql \
  operations_analytics/engines/__init__.py operations_analytics/engines/capacity.py \
  operations_analytics/engines/dispatch.py operations_analytics/engines/events.py \
  operations_analytics/engines/inventory.py operations_analytics/engines/process.py \
  operations_analytics/vendor/__init__.py operations_analytics/vendor/store_io.py; do
  mkdir -p "$(dirname "$workbench_dir/$file")"
  curl -q --fail --silent --show-error --location \
    --output "$workbench_dir/$file" "$workbench_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use writable temporary storage outside Git. The command creates a separate
network namespace for the replay.

```sh
TMPDIR=/dev/shm unshare --user --map-root-user --net \
  python3 -I -B examples/operations-analytics-workbench-replay/replay.py \
  --workbench-dir "$workbench_dir"
```

Expect `"result": "PASS"`. The replay verifies the stored revision chain and
completion event hashes, unchanged fixtures and database bytes on retry, and
SQLite integrity. The disposable workspace is removed on exit. The prepared
public files stay in `workbench_dir`.

[source]: https://github.com/TheOutlandsDev/outlands-public-tools/tree/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/operations-analytics-workbench
