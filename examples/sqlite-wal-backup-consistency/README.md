# SQLite WAL backup consistency replay

Compare a scratch copy of the main SQLite file with an online backup of a
fictional Maple Ferry ledger. Check both SQLite integrity and the exact rows.

## Run offline

The replay uses the Python standard library and was verified with Python 3.10
and SQLite 3.37.2. From the Blueprint root:

```sh
python3 -I -B examples/sqlite-wal-backup-consistency/replay.py
```

| Case | Expected result |
| --- | --- |
| Checkpointed baseline | Two committed rows total `24` after the fixture checkpoints its WAL. |
| Stale main-file copy | A third row commits to the WAL. The main-file copy passes `quick_check` and still totals `24`. A regular SQLite reader sees all three committed rows totaling `42`. |
| Online backup | A separate reader backs up the three committed rows totaling `42` while a writer holds a fourth row uncommitted. The backup opens by itself and contains exactly the three committed rows. |

## How it works

The [seed](seed.json) sets the rows and expectations. The replay disables
automatic checkpointing in the scratch database, checkpoints the baseline,
and confirms that the next commit changes the WAL while leaving the main
file's SHA-256 unchanged. It copies that file alone to demonstrate an
integrity check passing on stale data.

The backup uses [SQLite's online backup API](https://www.sqlite.org/backup.html)
through a separate read-only connection. The replay checks that the writer's
transaction remains open throughout the copy. It uses immutable read-only
connections for the finished scratch artifacts and an ordinary SQLite reader
for the source, so the source reader includes its WAL.

All databases and sidecars live in a temporary directory and are removed at
exit. The replay runs locally with fictional rows. See the
[SQLite WAL documentation](https://www.sqlite.org/wal.html) for how committed
pages remain in the WAL until a checkpoint.
