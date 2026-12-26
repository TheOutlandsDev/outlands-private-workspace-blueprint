# K3s Worker Return-to-Service Preview

Review a fictional worker after maintenance and before making it schedulable
again. The snapshot represents one control plane and two workers. The replay
checks the maintenance worker's own controller-reported Ready observation and
its post-maintenance probe. The peer's fresh evidence is a control for worker
identity. For the decision before maintenance, see the
[Worker Maintenance Drain Preview](../k3s-worker-maintenance-drain-preview/README.md).

The [seed](seed.json) supplies a fixed clock and an inclusive 60-second
freshness limit. Both observations must fall between maintenance completion and
the fixed clock. The result is advisory.

| Seeded case | Expected result |
| --- | --- |
| Fresh target evidence | `ready_for_review`. The target Ready evidence is 60 seconds old and its probe is 20 seconds old and passing. |
| Stale target evidence | `hold`. The target Ready evidence is 61 seconds old. The peer's fresh Ready observation leaves the target decision at hold. |
| Failed target probe | `blocked`. The target has fresh Ready evidence and a failed probe. The peer's passing probe leaves the target decision blocked. |

## Run offline

Use Linux, Python 3.10+, and `unshare` with user and network namespace support.
From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-worker-return-to-service-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"uncordons_performed": 0`, and `"cluster_writes": 0`. The replay reads
the fictional fixture and prints JSON. Keep real node evidence and cluster
configuration private.
