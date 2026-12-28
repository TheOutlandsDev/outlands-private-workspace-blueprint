# Post-Reboot Storage Acceptance replay

Evaluate fictional evidence that the intended storage came back after a reboot. The replay checks the current boot, the volume backing the intended target, and a receipt for a write, read-back, and cleanup on that mount. It reads only its bundled fixture and requires Python 3.10 or newer.

From the Blueprint root, run both commands.

```bash
python3 -I -B examples/post-reboot-storage-acceptance-replay/replay.py
python3 -I -B -m unittest discover -s examples/post-reboot-storage-acceptance-replay -p 'test_*.py'
```

| Evidence | Decision |
| --- | --- |
| Current boot, expected read-write volume, and a matching successful write, read-back, and cleanup | `VERIFIED` |
| Mount evidence or a probe is missing, only previous-boot evidence is supplied, or the mount reading is stale | `PENDING` |
| The target resolves to the root filesystem or another volume, or its expected volume is read-only | `HOLD` |
| The probe identifies another mount instance or predates the mount reading | `HOLD` |
| The write, read-back, or cleanup fails | `HOLD` |

The mount reading must be from the expected boot and at most 30 fictional ticks old. The probe must be dated at or after that reading and by evaluation, name the same boot, and match the target, volume, and mount-instance IDs. The two records represent declarations from imaginary observers. The probe declares the results of its three steps.

The program performs no mount or write operations. A top-level `PASS` means each fixture matched its expected decision and reason. Every report includes `live_checks_performed: false`.
