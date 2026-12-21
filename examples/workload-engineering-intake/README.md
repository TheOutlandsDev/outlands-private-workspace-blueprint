# Workload Engineering intake replay

Follow a fictional Program Tracker card into a local intake queue. From the
Blueprint root, run with Python 3.10+ and its SQLite module.

```sh
python3 -I -B examples/workload-engineering-intake/replay.py
```

| Seeded case | Expected result |
| --- | --- |
| Approved revision | The card and workload match the approval. Intake creates one queued job. |
| Repeat submission | Reopen SQLite and submit the same approved revision. Intake returns the original job ID and the queue still contains one job. |
| Stale approval | Update the board to revision 2, then submit approval for revision 1. Intake records the refusal and creates no jobs. |

The [fixture](seed.json) pins a trusted fictional approval against the
canonical request and card snapshot. The replay loads its board with the
[Program Tracker importer](../program-tracker-board-handoff/README.md).
SQLite checks the current revision and approval digest in the same
transaction that records the decision and creates the queued job. Each
card can have one queued job in the replay. Another approved request for
that card cannot replace its existing job.

Each case owns a disposable database. The queue stops at admission and
does not connect to workers or start a workload. The
[Compute Fabric Dispatch Handoff replay](../compute-fabric-dispatch-handoff/README.md)
covers the subsequent worker-selection and reservation checks.
