# Shutdown Save Confirmation replay

Check whether fictional evidence supports reviewing a cold backup after shutdown. The replay binds a declared final save and a separate runtime observation to the same maintenance run and service instance. It reads only its bundled fixture and requires Python 3.10 or newer.

From the Blueprint root, run both commands.

```bash
python3 -I -B examples/shutdown-save-confirmation-replay/replay.py
python3 -I -B -m unittest discover -s examples/shutdown-save-confirmation-replay -p 'test_*.py'
```

| Evidence | Decision |
| --- | --- |
| The expected checkpoint was committed at or before a successful graceful exit for the same run and instance | `READY_FOR_BACKUP_REVIEW` |
| The expected checkpoint was committed and a fresh observation still shows the instance running | `PENDING` |
| The exit was forced, returned a failure, or predates the save | `HOLD` |
| The save was missing, uncommitted, or from a different checkpoint or run | `HOLD` |
| The runtime observation is missing, stale, or from a different instance | `HOLD` |

All times are relative fixture ticks. The save must be committed at or after the shutdown request. A runtime observation must be at or after the save and at most ten ticks old. For an exit, the reported exit time must be at or after the save and at or before that observation. A save and exit in the same tick are accepted by the fixture clock.

The report describes the supplied receipts. The program starts no shutdown or backup and reports `execution_performed: false`. A top-level `PASS` means every fixture matched its expected decision and reason.
