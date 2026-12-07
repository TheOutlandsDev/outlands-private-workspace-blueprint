# Reservation recovery methods

The [scenario fixture](fixtures/scenario.json) provides a fixed UTC clock, one fictional owner, two jobs, and one invented worker and device. The application calls injected functions for fictional identity and for reservation and termination evidence. Node’s file-backed fixture store keeps the ledger in a disposable local directory.

| Step | Expected observation |
| --- | --- |
| Submit and reserve job A | A moves from `queued` to `reservation_held`. |
| Cancel A | A becomes `cancel_requested_held`, with its reservation retained. Job B is blocked. |
| Supply mismatched termination evidence | The operation is rejected and the reservation stays held. |
| Close and reopen the store normally | A appears as `recovery_held`, with `cancel_requested_held` preserved as its last known state. B is still blocked. |
| Supply matching fictional evidence | A becomes `cancelled`, its reservation is released, and B enters `queued`. |

The replay checks that denied attempts leave the store generation unchanged and that the final release and admission each save a new state. The [frozen report](fixtures/expected-report.json) is compared with the observed sequence by the test.

The example uses three Compute Fabric fixture modules and runs them against a fictional ledger. The replay exercises a normal close and reopen of disposable state. The fixture callbacks stand in for identity and worker evidence, and process-crash and power-loss recovery are outside the exercise.
