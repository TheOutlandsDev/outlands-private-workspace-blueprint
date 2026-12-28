# Restore Compatibility Preflight replay

Check a fictional backup manifest against the declared read capabilities and dependency inventory of an exact runtime build. The replay reads only its bundled fixture and requires Python 3.10 or newer.

From the Blueprint root, run both commands.

```bash
python3 -I -B examples/restore-compatibility-preflight-replay/replay.py
python3 -I -B -m unittest discover -s examples/restore-compatibility-preflight-replay -p 'test_*.py'
```

| Evidence | Decision |
| --- | --- |
| The selected runtime build declares support for the saved format, and its complete, fresh inventory matches every required version and SHA-256 | `READY_FOR_SCRATCH_RESTORE` |
| The selected runtime does not declare support for the saved format, or the evidence names a different build or backup | `HOLD` |
| A required dependency is missing or its version or checksum differs | `HOLD` |
| A required record is missing, duplicate, or invalid, or the dependency inventory is stale or incomplete | `HOLD` |

All times are relative fixture ticks. The inventory must be dated at or before evaluation and at most 20 ticks old. Runtime and inventory records must name the same selected runtime ID and version. Every dependency ID in a record must be unique. The replay checks exact pins and allows extra entries outside the required set.

The checksums and format support are declarations in the fixture. The replay compares those records and performs no restore. Every report includes `restore_performed: false`. A top-level `PASS` means every fixture matched its expected decision and reason.
