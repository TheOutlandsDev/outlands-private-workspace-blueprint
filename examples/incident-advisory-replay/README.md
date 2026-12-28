# Incident Advisory replay

Review fictional outage evidence from two observers and a separate heartbeat.
The replay shows when to wait for more evidence and when to ask an operator to
inspect a console. It evaluates the supplied fixture and prints a report.

## Run offline

From the Blueprint root, use Python 3.10 or later. The replay and tests use
only the Python standard library.

```sh
python3 -I -B examples/incident-advisory-replay/replay.py
python3 -I -B -m unittest discover -s examples/incident-advisory-replay -p 'test_*.py'
```

The [fixture](seed.json) uses a fixed clock. The replay checks every outcome
before printing `"result": "PASS"`.

| Fixture | Expected outcome |
| --- | --- |
| Missing witness | `unknown`. One observer is missing from the latest poll. |
| Stale heartbeat | `unknown`. The heartbeat observation does not belong to the latest poll. |
| Shared path | `unknown`. The two observers share a declared path. |
| Network outage | `unknown`. The observers report unhealthy paths. |
| Brief drop | `wait`. Two consecutive misses need a third confirmation. |
| Confirmed misses | `advisory`. Inspect the console before tick 110. |
| Expired confirmations | `unknown`. At tick 110, the confirmation window has expired. |
| Target reachable | `no_action`. An observer reached the target after earlier misses. |
| Heartbeat received | `no_action`. The latest heartbeat arrived after earlier misses. |

An advisory requires three polls ten seconds apart with the same observers,
declared paths, and heartbeat source. Each poll needs two unreachable reports
and a missed heartbeat aligned to that poll, with healthy paths and distinct
source and path labels. The advisory expires at the earlier of 15 seconds after
the latest poll or 30 seconds after the oldest confirmation.

The inputs are fictional declarations. The result is a recommendation for a
human operator. The replay reads only its checked-in fixture and performs no
network requests, service changes, or file writes.
