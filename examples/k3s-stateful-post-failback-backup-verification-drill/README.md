# K3s Stateful Post-Failback Backup Verification Drill

Verify that a backup made after a fictional stateful failback can recover the
first acknowledged write. The
[Cutover Acceptance Drill](../k3s-stateful-failback-cutover-acceptance-drill/README.md)
ends after the returning writer commits and reads back update 45. This drill
checks whether update 45 can be recovered from its backup.

The [fixture](seed.json) pins a controller, handoff, writer and volume identities,
generations, checkpoint, and fixed review time. Each case uses SQLite's backup
API to make a disposable artifact. The verifier checks the receipt's scope,
time, writer and digest, then restores eligible artifacts into a separate
temporary database. It checks integrity, the writer identity stored inside the
restored database, and the exact journal rows. The first acknowledged update
must be present, even if the receipt already claims it.

| Seeded case | Expected result |
| --- | --- |
| Current writer backup | `pass`. The restored journal contains update 45 from the expected writer, generation and volume. |
| Newer capture from the former writer | `hold`. The backup is ineligible and the verifier creates no restore database. |
| Matching receipt with an incomplete backup | `blocked`. The scratch restore passes its integrity check but ends at update 44. |

The drill checks fictional evidence and disposable databases. Keep real
backups, credentials, workloads, and volume identities private.

## Run offline

Use Linux with Python 3.10+, SQLite support, and `unshare` user and network
namespace support. Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-stateful-post-failback-backup-verification-drill/replay.py
```

Expect `"result": "PASS"`, unchanged fixture, source and backup hashes, and
`"cleanup_verified": true`. The counters for live backups, restores, storage
writes and cluster writes are all zero.
