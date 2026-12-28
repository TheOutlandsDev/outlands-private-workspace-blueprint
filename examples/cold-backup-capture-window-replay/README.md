# Cold Backup Capture Window replay

Check fictional evidence that a backup captured the expected checkpoint after shutdown while the volume had no active writers. The replay reads only its bundled fixture and requires Python 3.10 or newer.

From the Blueprint root, run both commands.

```bash
python3 -I -B examples/cold-backup-capture-window-replay/replay.py
python3 -I -B -m unittest discover -s examples/cold-backup-capture-window-replay -p 'test_*.py'
```

| Evidence | Decision |
| --- | --- |
| Confirmed shutdown, completed capture of the expected checkpoint, and complete coverage with no active writer in the capture window | `READY_FOR_REVIEW` |
| The capture starts before the shutdown or in the same tick, or a writer overlaps capture | `HOLD` |
| A receipt is missing, unconfirmed, or incomplete, or it belongs to another run, volume, or checkpoint | `HOLD` |
| Writer observation is missing, reports a gap, or fails to cover the full capture window | `HOLD` |

All times are relative fixture ticks. The shutdown, capture, and writer observations must name the same run and volume. The completed capture must start strictly after the confirmed shutdown and finish by evaluation. The declared continuous writer observation must cover both capture endpoints. Each writer interval records its start and stop ticks. A null stop means it was still active at the end of observation. The replay holds if a writer stops at capture start or starts at capture finish because the fixture clock cannot establish ordering within a tick.

`READY_FOR_REVIEW` applies to the supplied capture evidence. The program starts no shutdown, backup, or restore, and reports `execution_performed: false`. A top-level `PASS` means every fixture matched its expected decision and reason.
