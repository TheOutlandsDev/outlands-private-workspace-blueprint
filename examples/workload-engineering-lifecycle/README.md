# Workload Engineering lifecycle drill

Follow a fictional approved board card through intake, worker selection,
dispatch, acknowledgment, result verification, and lease release. Run from
the Blueprint root with Python 3.10+ and SQLite.

[![OUTLANDS Workload Engineering Lifecycle showing all three lease outcomes and both saved job links](../../assets/workload-engineering-lifecycle-branded.jpg)](../../assets/workload-engineering-lifecycle-branded.jpg)

*Verified completion frees the worker for the second job. A lost acknowledgment
or a conflicting result leaves the first lease held and the second job queued.*

```sh
python3 -I -B examples/workload-engineering-lifecycle/replay.py
```

| Seeded case | Expected result |
| --- | --- |
| Complete the handoff | The worker acknowledges the first job and returns the approved result. The verified completion releases its lease, so the second job can reserve the worker. |
| Lose the acknowledgment | Reopening the ledger after the timeout records acceptance as unknown. Retrying intake and dispatch preserves the original job and lease. The second job stays queued. |
| Reject a conflicting result | The worker acknowledges the first job, but the result bytes fail the pinned hash check. The first job keeps its lease and the second stays queued. |

The [fixture](seed.json) pins the elapsed clock ticks and expected ledger
states. Each case uses one disposable SQLite ledger. The drill reuses the
[Program Tracker importer](../program-tracker-board-handoff/README.md),
[intake approval](../workload-engineering-intake/README.md),
[dispatch](../compute-fabric-dispatch-handoff/README.md),
[acknowledgment](../compute-fabric-worker-acknowledgment/README.md), and
[completion](../compute-fabric-completion-release/README.md) checks.
The drill records one durable link from each admitted job ID to its Compute
Fabric job ID. It checks that the worker has no held lease immediately
after verified completion and before the second job takes the slot.

All workers, cards, approvals, and results are fictional. No worker process,
external scheduler, network connection, or credential is needed.
