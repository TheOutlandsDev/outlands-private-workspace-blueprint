# K3s Stateful Workload Preflight replay

Check a proposed placement for a fictional stateful workload. The fixture
supplies a control plane, two workers, a fixed clock, Ready observations, and
the worker to which a local volume is bound. The replay evaluates a narrow
advisory rule for the chosen worker. Actual Kubernetes scheduling and storage
admission need their own validation.

| Seeded case | Expected result |
| --- | --- |
| Eligible placement | `eligible`. `service-worker` has a Ready observation exactly 60 seconds old, within the inclusive limit. Volume `records-data` is bound to that worker. |
| Stale readiness | `hold`. The same worker's observation is 61 seconds old. The report names the worker whose Ready evidence needs refreshing. |
| Storage mismatch | `blocked`. Both workers have fresh Ready evidence, but `records-data` is bound to `job-worker`. The report names both the chosen worker and the volume's worker. |

The replay reads only [the fixture](seed.json), prints advisory JSON, and
checks its SHA-256 before and after. It uses no Kubernetes client, credentials,
network connection, or cluster writes. A blocked case leaves the proposed
target in the report so an operator can review it.

## Run offline

Use Linux, Python 3.10+, and `unshare` with user and network namespace support.
From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-stateful-workload-preflight/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`, and
`"cluster_writes": 0`. The replay creates no scratch files or services. Keep
actual cluster inventory and storage state in your own deployment records.
