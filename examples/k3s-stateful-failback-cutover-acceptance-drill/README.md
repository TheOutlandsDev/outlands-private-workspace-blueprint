# K3s Stateful Failback Cutover Acceptance Drill

Rehearse the first write after a fictional failback. The
[Resync Verification Drill](../k3s-stateful-failback-resync-verification-drill/README.md)
checks that the returning journal catches up while the returning worker is
fenced. This drill starts with that matched journal and checks the next handoff.

The [fixture](seed.json) pins a controller, two worker and volume identities,
their writer generations, the resync checkpoint, and a fixed review time. The
replay checks the outgoing fence evidence and timing before transferring the
writer role inside a disposable SQLite database. In the accepted case, the old
writer and a request for the wrong volume each fail to append. The returning
writer commits exactly one row. A fresh read-only connection verifies database
integrity, the writer, and the entire journal including that row.

| Seeded case | Expected decision |
| --- | --- |
| Outgoing writer fenced and checkpoint matches | `pass`. The returning writer commits and reads back update 45 on the expected volume. |
| Outgoing writer can still write | `blocked`. No writer change or new row. |
| Active checkpoint advances after resync | `hold`. No writer change or new row. Handoff requires fresh resync evidence. |

The replay models fencing from recorded evidence and uses a SQLite transaction
for the simulated cutover. Live acceptance requires verifying the actual
storage fence and writer state. Keep real checkpoint, workload, and volume
identities private.

## Run offline

Use Linux with Python 3.10+, SQLite support, and `unshare` user and network
namespace support. Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-stateful-failback-cutover-acceptance-drill/replay.py
```

Expect `"result": "PASS"`, unchanged fixture hashes, and
`"cleanup_verified": true`. The counters for live cutovers, restores, storage
writes, and cluster writes are all zero.
