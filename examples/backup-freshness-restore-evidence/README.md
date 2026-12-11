# Backup freshness and restore evidence replay

Determine whether the fictional Copper Orchard service has a recent backup
and a passing restore receipt for the same artifact.

## Run offline

From the Blueprint root, use Python 3.10 or later with its standard library.

```sh
python3 -I -B examples/backup-freshness-restore-evidence/replay.py
```

The runner reads only [the checked-in seed](seed.json) and exits zero when all
three observed results match their frozen expectations.

| Case | Expected result |
| --- | --- |
| Fresh backup and matching restore | `ready`. The 8-hour-old backup has a passing restore receipt for the same service, backup ID, and SHA-256. |
| Stale backup and recent job success | `stale`. The recent run wrote zero bytes. The newest usable backup is 25 hours old, even though it has a matching restore receipt. |
| Fresh backup and conflicting restore receipts | `restore_unverified`. One passing receipt matches the digest but has a different backup ID. Another matches the ID but has a different digest. |

## How it works

The fixture freezes the UTC clock and sets a 24-hour freshness limit.
The checker selects the newest successful, nonempty backup receipt for the
service at or before that clock. Missing evidence or multiple newest receipts
with the same capture time yield `backup_unverified`. Exactly 24 hours old
is still fresh.

A fresh backup is `ready` only when a passing receipt binds to the same
service, backup ID and SHA-256, with the restore completed between the backup
capture and the frozen clock. Each result gives the selected backup ID and
its age in seconds, or null for both when selection is unverified.

These are fictional receipts for an evidence decision. The replay performs
no backup or restore and opens no backup files. Keep real backup receipts,
paths, repositories, and logs outside the example.
