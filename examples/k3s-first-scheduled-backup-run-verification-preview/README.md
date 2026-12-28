# K3s First Scheduled Backup Run Verification Preview

Review the first scheduled backup after a fictional writer handoff. The
[Scheduled Backup Ownership Handoff Preview](../k3s-scheduled-backup-ownership-handoff-preview/README.md)
checks ownership before the run. This preview checks the completion receipts
and artifact evidence for that run slot.

The [fixture](seed.json) fixes the controller, workload, schedule, run slot,
review time, current writer, volume, generation, and expected checkpoint.
The controller's capture must cover both worker paths from the run slot
through the review tick. Matching successful scheduled receipts count by run ID. Identical copies of
a receipt count once. A manual receipt does not count as scheduled completion.

The sole successful scheduled run must report the expected writer, volume,
generation, and checkpoint. Its artifact must match the run and source,
have been captured during the run, and match the recorded byte count and
SHA-256 of the fictional payload. The preview checks supplied evidence without
starting a backup or restoring an artifact.

| Seeded case | Expected decision |
| --- | --- |
| One scheduled completion with matching artifact evidence | `pass`. A repeated copy of the same receipt still represents one run. |
| Manual backup only | `hold`. The scheduled completion is missing. |
| Both workers complete the same scheduled slot | `blocked`. The report lists both distinct run IDs. |

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-first-scheduled-backup-run-verification-preview/replay.py
```

Expect `"result": "PASS"`, unchanged fixture hashes, and zero jobs started,
live backups, restores, or writes. Keep actual schedules, receipts, volumes,
and backup data private.
