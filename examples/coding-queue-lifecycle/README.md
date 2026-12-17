# Coding Queue Lifecycle replay

Replay manifest admission, request budgeting, cancellation, settlement, and
reviewed recovery in a single disposable SQLite ledger per case. Run from the
Blueprint root with Python 3 and its standard-library SQLite module.

```sh
python3 -I -B examples/coding-queue-lifecycle/replay.py
```

| Seeded case | Expected result |
| --- | --- |
| Reach the approved limit | Admission succeeds. Two requests use the full approved cap and the third is refused. |
| Cancel and recover | Cancellation holds the original queue and preserves its first task and request reservations. Recovery waits for matching stop evidence and a new manifest approval. The follow-on carries only the unstarted task and has one request left under the original cap. At the original deadline, requests are refused. |
| Reject changed input | The pinned source text changes before admission. The replay returns `SOURCE_DIGEST_MISMATCH` with zero queues, tasks, and reservations. |

The [fixture](seed.json) freezes the source text, approvals, seeded clock
ticks, and expected ledger rows. It uses the public fictional lesson pack
and the Blueprint's existing admission, budget, cancellation, and recovery
checks. Each request reservation counts against the original approved
manifest, including reservations from its single direct follow-on. The
deadline uses ticks elapsed from the original queue start, and this fixture
uses one aggregate limit for all tasks.

The replay treats approvals and stop evidence as trusted fictional inputs.
It reopens each database to check the committed rows and verifies that the
temporary directory has been removed. It runs offline with no services or
workers and needs no credentials.
