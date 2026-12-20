# Compute Fabric Completion and Lease Release replay

Verify the result for a fictional accepted job and make its worker available
for the next job. Run from the Blueprint root with Python 3.10+ and SQLite.

```sh
python3 -I -B examples/compute-fabric-completion-release/replay.py
```

| Seeded case | Expected result |
| --- | --- |
| Verified completion | The receipt matches the accepted job, worker, and lease. The result bytes match the pinned SHA-256. The ledger records completion and lets the next job reserve the worker. |
| Duplicate receipt | Reopen SQLite after the next job has a lease and retry the first job's receipt. The original completion and the newer lease stay intact. |
| Conflicting evidence | Reject a wrong lease and an altered result. The first lease stays held and the next job stays queued. |

The [seed](seed.json) freezes the clock, result text and digest, and expected
ledger state. The replay begins with a reservation and a matching
[worker acknowledgment](../compute-fabric-worker-acknowledgment/README.md).
One SQLite transaction checks the receipt against that accepted job and
records its completion. The held-lease view excludes completed jobs and
keeps the historical reservations and dispatches available for review.
A database trigger checks worker availability inside the existing handoff
transaction when the next job requests a reservation.

This replay models one active lease per fictional worker. The fixture stands
in for trusted result evidence. It runs offline with disposable SQLite and
does not launch jobs, connect to workers, or use credentials.
