# Scheduled Collector Recovery replay

Verify that a fictional collector produced a fresh snapshot on its scheduled path after a repair. The replay checks the receipt, snapshot identity, observation time, byte count, and SHA-256 of the exact payload bytes. It uses Python 3.10 or newer and reads only the bundled fictional fixture.

From the Blueprint root, run both commands.

```bash
python3 -I -B examples/scheduled-collector-recovery-replay/replay.py
python3 -I -B -m unittest discover -s examples/scheduled-collector-recovery-replay -p 'test_*.py'
```

| Evidence | Decision |
| --- | --- |
| The expected scheduled run succeeded, and its fresh snapshot matches the run, source, byte count, and SHA-256 | `VERIFIED` |
| The receipt is missing or only a manual run reported a result | `PENDING` |
| The scheduled run failed, belongs to another run or source, or falls outside the recovery window | `HOLD` |
| The snapshot is missing, stale, reused, or attached to the wrong run or source | `HOLD` |
| The payload is truncated or changes without changing its byte count | `HOLD` |

The scheduled run must start after the fictional repair and finish by evaluation. The separately supplied snapshot must point to the same run and source, match the snapshot ID in the receipt, and differ from the previous snapshot ID. Capture must fall between run start and finish inclusive, and can be at most 30 fictional ticks old. The replay encodes the fixture's payload text as UTF-8 and verifies its exact byte count and SHA-256. The fixture supplies the declared receipt, which represents evidence from the fictional collector.

A top-level `PASS` means every fixture matched its expected decision and reason. Every report includes `live_checks_performed: false`.
