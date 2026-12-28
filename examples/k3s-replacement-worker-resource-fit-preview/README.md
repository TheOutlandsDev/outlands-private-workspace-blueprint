# K3s Replacement Worker Resource Fit Preview

Review whether a fictional workload's CPU and memory requests fit on its
approved replacement worker. The [fixture](seed.json) supplies a control plane,
two workers, and a fixed clock. This step follows the
[Replacement Worker Scheduling Policy Preview](../k3s-replacement-worker-scheduling-policy-preview/README.md).

The replay checks the target's UID, Ready and schedulable flags, and snapshot
age. The snapshot must come from the replacement window and be at most 60
seconds old. With fresh evidence, the replay subtracts the effective requests
already assigned to the target from its allocatable CPU and memory, then
compares the remaining quantities with the incoming workload's effective
requests. The fixture provides normalized totals in millicores and MiB.
Results are advisory and cover this resource check on the chosen worker.

See [Kubernetes resource requests](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/#how-pods-with-resource-requests-are-scheduled)
and [Node Allocatable](https://kubernetes.io/docs/tasks/administer-cluster/reserve-compute-resources/#node-allocatable)
for the concepts used in the calculation.

| Seeded case | Expected decision |
| --- | --- |
| Exact fit | `ready_for_review`. At the inclusive 60-second boundary, 500 millicores and 512 MiB remain, exactly matching the incoming requests. |
| CPU shortfall | `blocked`. The target is short by one millicore. The other worker's available capacity does not count toward the target. |
| Stale target snapshot | `hold`. The target snapshot is 61 seconds old. The report leaves remaining capacity and shortfall unevaluated. |

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-replacement-worker-resource-fit-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`, and
`"cluster_writes": 0`. The replay reads the fictional fixture and prints a
report. Keep actual node capacities and workload requests private.
