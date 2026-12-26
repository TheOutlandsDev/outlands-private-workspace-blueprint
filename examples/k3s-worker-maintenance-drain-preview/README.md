# K3s Worker Maintenance Drain Preview

Review one fictional workload before taking `service-worker` out of service.
The snapshot contains a control plane, the maintenance worker, and a Ready
alternate worker, `job-worker`. The replay compares the workload's CPU and
memory requests with the alternate's declared capacity and checks the supplied
disruption allowance and local volume binding. Its result is advisory.

| Seeded case | Expected result |
| --- | --- |
| Ready for review | The stateless workload requests 500 millicores and 384 MiB. The Ready alternate has 1,200 millicores and 768 MiB available, and the disruption allowance is one. Returns `ready_for_review` with a proposed move. |
| Hold for availability | The same workload fits on the alternate, but the declared disruption allowance is zero. Returns `hold` with no proposed move. |
| Block for local storage | The alternate is Ready with enough resources and the allowance is one. The workload still has a local volume bound to the maintenance worker. Returns `blocked` with no proposed move. |

The allowance in the fixture is a declared input. A real drain requires checking
current policy, workload placement, and local storage separately. For the
storage dependency, see the [single-writer handoff and rollback replay](../k3s-single-writer-handoff-rollback/README.md).

## Run offline

Use Linux, Python 3.10+, and `unshare` with user and network namespace support.
From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-worker-maintenance-drain-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"evictions_performed": 0`, and `"cluster_writes": 0`. The replay reads
the [seed](seed.json), prints advisory JSON, and creates no scratch files or
services. Keep actual workload data, node mappings, and cluster state private.
