# Coding Queue Recovery replay

Recover a fictional coding queue from a disposable SQLite ledger. From the
Blueprint root, run with Python 3 and its standard-library SQLite module:

~~~sh
python3 -I -B examples/coding-queue-recovery/replay.py
~~~

| Seeded case | Expected result |
| --- | --- |
| Duplicate submission | SQLite keeps one queue reservation and preserves the original task row. |
| Uncertain outcome | Recovery reopens the ledger and sees a reserved task with no recorded outcome. It marks the task uncertain and the queue held. No retry or new reservation is written. |
| Partial recovery | An approval matches the digest of a new manifest listing exactly the original unstarted tasks, in order. The replay reserves one follow-on queue and preserves the original task states. |

The [seed](seed.json) contains fictional task IDs, ledger states, a reviewed
recovery manifest, and expected outcomes. A unique queue ID prevents duplicate
reservations. The recovery transaction checks the held queue and its unstarted
tasks before inserting a follow-on reservation and its task rows. A unique
source queue ID prevents a second follow-on reservation.

The replay closes and reopens a temporary database for each case. It removes
the database files after verification. It treats the approval as a trusted
fixture and never launches a worker. It needs no model, credentials, or
network access.
