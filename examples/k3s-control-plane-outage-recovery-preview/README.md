# K3s Control Plane Outage and Recovery Preview

Review a fictional control plane and two workers after a K3s API outage. The
[seed](seed.json) supplies a fixed clock, an inclusive 60-second freshness limit,
and observations keyed by worker. The preview requires a fresh successful API
probe. Each worker then needs its own fresh Ready observation taken after the
recorded API recovery time. The result is advisory.

| Seeded case | Expected result |
| --- | --- |
| API unavailable | `hold`. Both workers have cached Ready observations. Their review waits for the API. |
| API recovered, evidence incomplete | `hold`. The job worker has a 41-second-old observation from before recovery. The report identifies only the job worker as pending. |
| API recovered, both workers verified | `ready_for_review`. Both workers have fresh Ready observations taken after recovery. |

For an individual worker after planned maintenance, see the
[Worker Return-to-Service Preview](../k3s-worker-return-to-service-preview/README.md).

## Run offline

Use Linux, Python 3.10+, and `unshare` with user and network namespace support.
From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-control-plane-outage-recovery-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`, and
`"cluster_writes": 0`. The replay reads the fictional fixture and prints JSON.
Keep real topology, worker observations, and cluster configuration private.
