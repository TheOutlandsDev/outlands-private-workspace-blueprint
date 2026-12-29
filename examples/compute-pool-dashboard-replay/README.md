# Compute Pool dashboard replay

Inspect one fictional worker, its active lease, the queue, and completion
history. The three independent snapshots come from disposable SQLite
ledgers. Use the snapshot buttons to compare them.

| Snapshot | Active job | Acknowledgment | Queue | Completed |
| --- | --- | --- | --- | --- |
| Awaiting acknowledgment | Alder | Pending | Birch | None |
| Acknowledgment timed out | Alder | Unknown, lease held | Birch | None |
| Completed and reassigned | Birch | Pending | Empty | Alder |

Each snapshot has zero available slots. In the last case, the worker
briefly becomes available after Alder completes, then Birch takes its slot.
The replay separately checks that intermediate state in SQLite.

[![Branded Compute Pool dashboard showing Birch holding the active lease, an empty queue, and Alder in completion history](../../assets/compute-pool-branded.jpg)](../../assets/compute-pool-branded.jpg)

*Completed and reassigned, captured in Chromium from the fictional replay.*

## Run offline

From the Blueprint root with Python 3.10+ and its SQLite module:

```sh
python3 -I -B examples/compute-pool-dashboard-replay/replay.py
dashboard_path="$(mktemp --suffix=.html)"
python3 -I -B examples/compute-pool-dashboard-replay/replay.py --dashboard > "$dashboard_path"
printf '%s\n' "$dashboard_path"
```

Open the printed file in Chromium. The automated browser check uses an
installed Chromium or Chrome executable and a fresh temporary profile.
Set `COMPUTE_POOL_CHROMIUM` to select a specific executable.

```sh
python3 -I -B examples/compute-pool-dashboard-replay/browser_check.py
```

The [fixture](seed.json) pins the expected snapshots. The replay reuses the
[dispatch](../compute-fabric-dispatch-handoff/README.md),
[acknowledgment](../compute-fabric-worker-acknowledgment/README.md), and
[completion](../compute-fabric-completion-release/README.md) examples.
It projects only the selected worker's active lease, queue, and completion
history. Rendering uses bundled files, and the page uses no network or
credentials.
