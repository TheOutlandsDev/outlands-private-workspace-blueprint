# Post-Maintenance Client Acceptance replay

Replay an operator's acceptance decision after a fictional maintenance run. A healthy service with missing client evidence stays pending. Acceptance requires the same fictional client to join, reconnect, and report the expected saved checkpoint. The replay requires Python 3.10 or newer and reads its bundled synthetic fixture offline.

From the Blueprint root, run both commands.

```bash
python3 -I -B examples/post-maintenance-client-acceptance/replay.py
python3 -I -B -m unittest discover -s examples/post-maintenance-client-acceptance -p 'test_*.py'
```

| Fixture | Decision |
| --- | --- |
| Healthy service, join or reconnect evidence still missing | `PENDING` |
| Healthy service, same client joins and reconnects with the expected checkpoint | `ACCEPTED` |
| Client reconnects with the wrong checkpoint | `HOLD` |
| Evidence is from a different run, stale, or future-dated | `HOLD` |
| Reconnect comes from another client or occurs before the join | `HOLD` |
| Service is unhealthy, join fails, or reconnect fails | `HOLD` |

Both observations must name the current maintenance run. Their timestamps must be at or after maintenance finished and at or before evaluation, and each must be at most 30 fictional ticks old. A reconnect must occur strictly after the join. `PENDING` means the required evidence is incomplete. `HOLD` means the supplied records fail an acceptance check.

The fixture represents declarations an operator would collect. The top-level `PASS` means each fixture matched its expected decision and reason. `ACCEPTED` is a decision about a fictional case. Every report includes `live_checks_performed: false`.
