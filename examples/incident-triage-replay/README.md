# Incident Triage replay

Turn a queued alert for a fictional service into a case in a disposable SQLite
ledger. The replay covers the queue-to-case handoff. For evidence capture and
resolution after a case exists, see the
[Steven Incident Ledger replay](https://github.com/TheOutlandsDev/steven-incident-ledger#run-the-seeded-replay).

[![OUTLANDS Incident Triage evidence showing Case #1 opened, a retry reusing it, and an unknown service held in the queue](../../assets/incident-triage-branded.jpg)](../../assets/incident-triage-branded.jpg)

*Branded evidence view captured in Chromium from the three fictional replay results.*

## Run offline

From the Blueprint root, use Python 3.10 or later.

```sh
python3 -I -B examples/incident-triage-replay/replay.py
```

The command uses only Python's standard library and the checked-in
[fixture](seed.json). It starts with an empty incident ledger and verifies the
three cases in order.

| Case | Expected result |
| --- | --- |
| Known service | Opens case `1` for the queued alert and leaves exactly one incident. |
| Retry | Returns the original case `1` through a new SQLite connection. The incident rows remain the same. |
| Unknown service | Leaves the alert queued with reason `unknown_service` and no case ID. The incident count remains one. |

## How it works

The queue keeps a stable alert ID and the reported service ID. An incident
references one alert ID, with a unique constraint that permits a single case
per alert. [SQLite starts a write transaction](https://www.sqlite.org/lang_transaction.html)
before the lookup and keeps the lookup and write in the same transaction. For an unregistered service, the transaction
records only the pending reason. The replay re-reads the stored incident rows
and queue state after each transaction.

The script prints only the fictional outcomes and verifies that its temporary
directory is removed. It uses no live alerts, service names, case records,
credentials, or network services.
