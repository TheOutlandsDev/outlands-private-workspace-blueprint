# Coding Queue Budget Enforcement replay

Check a fictional request reservation against task and queue limits and a
deadline. From the Blueprint root, run with Python 3 and its standard-library
SQLite module:

~~~sh
python3 -I -B examples/coding-queue-budget-enforcement/replay.py
~~~

| Seeded case | Expected result |
| --- | --- |
| Last request within budget | At tick 59, a request brings the queue from four to five reservations and the task from one to two. |
| Queue budget exhausted | At tick 59, the queue already has five reservations and the task has room. The request returns `QUEUE_BUDGET_EXHAUSTED` and both counts stay unchanged. |
| Deadline reached | At tick 60, both budgets have room. The request returns `DEADLINE_REACHED` and writes no reservation. |

The [seed](seed.json) supplies the clock ticks, limits, fictional reservation
history, and expected results. The deadline is exclusive. SQLite checks the
limits and writes a reservation in the same transaction. The replay reopens
the ledger to verify the committed counters and exact row changes.

The replay removes the temporary ledgers after verification. It launches no
worker and needs no model, credentials, or network access. [Coding Queue
Recovery](../coding-queue-recovery/README.md) shows how a fictional queue
handles a previously reserved task with an uncertain outcome.
