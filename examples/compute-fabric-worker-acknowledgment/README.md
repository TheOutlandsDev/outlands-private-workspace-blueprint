# Compute Fabric Worker Acknowledgment replay

Reconcile a fictional worker response against a recorded dispatch. Run from
the Blueprint root with Python 3.10+ and its standard-library SQLite module.

```sh
python3 -I -B examples/compute-fabric-worker-acknowledgment/replay.py
```

| Seeded case | Expected result |
| --- | --- |
| Matching acknowledgment | The job, worker, and lease match. Acceptance is recorded once, and repeating the response after reopening SQLite leaves the original record intact. |
| Missing acknowledgment | The job is waiting before the deadline. At the deadline, the ledger records that acceptance is unknown and keeps the reservation held. A later response leaves that decision in place. |
| Mismatched acknowledgment | A wrong job, worker, or lease is rejected. There is no acceptance record, and the original dispatch and reservation are preserved. |

The [seed](seed.json) fixes the elapsed ticks and fictional responses.
The replay creates its initial reservation and dispatch using the
[Dispatch Handoff replay](../compute-fabric-dispatch-handoff/README.md).
Each check opens the same disposable SQLite ledger afresh. One transaction
queries the dispatched job and its reservation and records the outcome once.
The original dispatch and lease are compared after every check.

The deadline is measured from the recorded dispatch tick. An unresolved
timeout holds the reservation for review and creates no new dispatch.
The replay trusts its bundled fixtures and runs without worker transport,
credentials, or network access.
