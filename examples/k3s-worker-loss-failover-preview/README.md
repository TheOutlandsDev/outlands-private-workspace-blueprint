# K3s Worker Loss and Failover Preview

Review a fictional worker loss while the control-plane API is available. The
[seed](seed.json) supplies a fixed clock and an inclusive 60-second freshness
limit for the API and worker observations. The replay checks the alternate
worker's readiness and capacity before proposing a replacement for review.

| Seeded case | Expected result |
| --- | --- |
| Stale source evidence | `hold`. The source's unreachable observation is 61 seconds old. Refresh its evidence even though the alternate is Ready. |
| Replica-safe stateless workload | `ready_for_review`. The unreachable observation is 60 seconds old, the alternate has capacity, and the workload can safely run multiple replicas. |
| Single writer with unverified isolation | `blocked`. The alternate is Ready and the receipt matches the workload, destination, checkpoint ID, and bytes. The source's write isolation still needs confirmation. |

For writer isolation and restore evidence during a planned move, see the
[Single-Writer Handoff and Rollback replay](../k3s-single-writer-handoff-rollback/README.md).
A live failover requires its own validation of workload, storage, and writer
state.

## Run offline

Use Linux, Python 3.10+, and `unshare` with user and network namespace support.
From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-worker-loss-failover-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"failovers_performed": 0`, and `"cluster_writes": 0`. The advisory replay
reads only the fictional fixture and prints JSON. Keep real cluster, workload,
and storage records private.
