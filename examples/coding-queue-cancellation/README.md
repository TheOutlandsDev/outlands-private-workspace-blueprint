# Coding Queue Cancellation replay

Verify how cancellation stops new task reservations and how evidence of a
stop clears a hold on recovery. From the Blueprint root, run with Python 3
and its standard-library SQLite module:

~~~sh
python3 -I -B examples/coding-queue-cancellation/replay.py
~~~

| Seeded case | Expected result |
| --- | --- |
| Cancel before the first reservation | The queue enters a hold. Both tasks stay unstarted and the reservation ledger stays empty. |
| Cancel after one reservation | The first reservation remains recorded, the second task stays unstarted, and the held queue refuses another reservation after reopen. |
| Recover after settlement | The approved follow-on manifest is held while the first task's stop is unconfirmed. Evidence for another reservation is rejected. Matching evidence records the stop and allows one follow-on queue containing only the unstarted task. |

The [seed](seed.json) provides fictional tasks, stop evidence, and a
digest-bound approval for the follow-on manifest. Stop evidence must match
the held queue, task, and reservation. A confirmed stop leaves the original
task's result uncertain and preserves its reservation record. The original
queue stays held.

The replay reuses [Coding Queue Recovery](../coding-queue-recovery/README.md)
to check the reviewed manifest and reserve only unstarted work. It verifies
the committed records after reopening each database, then removes the
temporary files. The seeded settlement stands in for a worker receipt. The
replay launches no worker and needs no credentials or network access.
