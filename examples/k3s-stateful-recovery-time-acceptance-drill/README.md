# K3s Stateful Recovery Time Acceptance Drill

Measure the elapsed time from a fictional disruption to the first successful
client read of the expected checkpoint on a verified replacement. This follows
the [Stateful Recovery Point Selection Preview](../k3s-stateful-recovery-point-selection-preview/README.md).

The [fixture](seed.json) supplies a fixed review clock, a fictional controller,
an expected client, and a replacement Pod on another worker. The disruption,
replacement readiness, and eligible reads must share the expected recovery ID
and observer. A successful read must match the expected client, replacement
Pod, worker, workload, volume, and checkpoint. It must occur after or at
verified readiness and at or before the review clock. The earliest eligible
read ends the recovery-time measurement.

| Seeded case | Expected decision |
| --- | --- |
| Verified read at the five-minute limit | `pass`. The first matching client read occurs 300 seconds after disruption. |
| Client read is late despite earlier readiness | `blocked`. Readiness arrives after 120 seconds. The first valid read arrives at 360 seconds. |
| Only the prior workload responds | `hold`. There is no successful read tied to the verified replacement, so no recovery time can be reported. |

The replay evaluates fictional records. A live recovery drill needs its own
client and workload evidence.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

~~~sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-stateful-recovery-time-acceptance-drill/replay.py
~~~

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`, and zero for
`live_probes`, `live_restores`, and `cluster_writes`.
