# K3s Service Endpoint Failover Verification

Review endpoint evidence for a fictional workload after moving from one worker
to another. The [seed](seed.json) supplies one control plane, two workers, a fixed
clock, and an inclusive 60-second freshness limit. The replay requires a Ready
endpoint record for the replacement worker observed after the recorded failover.
It then checks the workload ID through a disposable loopback HTTP listener.

| Seeded case | Expected result |
| --- | --- |
| Fresh replacement and matching identity | `passed`. The replacement worker has a 60-second-old endpoint observation and the loopback response identifies the expected workload. |
| Stale former-worker endpoint | `hold`. The record points to the former worker and is 61 seconds old. The replay skips the HTTP probe. |
| HTTP 200 with the wrong identity | `rejected`. The replacement evidence is fresh, but the loopback response identifies a different workload. |

The endpoint records are fictional. The HTTP probe and socket teardown run
against loopback. For the decision before an unplanned replacement, see the
[Worker Loss and Failover Preview](../k3s-worker-loss-failover-preview/README.md).

## Run offline

Use Linux, Python 3.10+, `ip`, and `unshare` with user and network namespace
support. From the Blueprint root:

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/k3s-service-endpoint-failover-verification/replay.py
'
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"probe_attempts": 2`, `"listeners_closed": 2`, and `"cluster_writes": 0`.
The replay checks that each listener refuses a connection after closing.
Keep real endpoints, workload identities, and cluster configuration private.
