# Maintenance Window Conflict replay

Check a fictional restart request against backup and restore jobs that might use the same volume. The replay reads its bundled fixture, reports conflicting or unverified job IDs, and requires only Python 3.10 or newer.

From the Blueprint root, run both commands.

```bash
python3 -I -B examples/maintenance-window-conflict-replay/replay.py
python3 -I -B -m unittest discover -s examples/maintenance-window-conflict-replay -p 'test_*.py'
```

| Evidence | Decision |
| --- | --- |
| Fresh, complete inventory and a clear requested volume window | `READY_FOR_REVIEW` |
| A scheduled job overlaps on the same volume | `DEFER` |
| A job is still running on the same volume, including past its planned end | `DEFER` |
| Inventory is missing, incomplete, stale, or invalid | `HOLD` |
| A scheduled start has passed with no updated state, or a completion record is unverified | `HOLD` |

All times are relative fixture ticks. Planned windows include their start and exclude their end, so two planned windows that only touch do not overlap. The inventory must be at most 15 ticks old and dated at or before evaluation. A job on the requested volume reported as finished needs a completion time between its planned start and the inventory observation, inclusive. The replay checks uncertainty before reporting any volume conflicts.

`READY_FOR_REVIEW` leaves the decision to the operator. No jobs are registered or started. Every report includes `execution_performed: false`. A top-level `PASS` means all fictional decisions matched the fixture.
