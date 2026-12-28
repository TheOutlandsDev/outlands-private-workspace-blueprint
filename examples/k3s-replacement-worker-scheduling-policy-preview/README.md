# K3s Replacement Worker Scheduling Policy Preview

Review a proposed workload placement on an approved replacement worker. The
[fixture](seed.json) supplies a fictional control plane, two workers, a workload,
and a fixed clock. The replay checks the target's approved UID, Ready and
schedulable flags, and the freshness of its policy snapshot. The snapshot must
be from the replacement window and at most 60 seconds old.

For the chosen worker, the replay requires each workload `nodeSelector` entry
to match a node label. It then checks every `NoSchedule` taint against the
workload's explicit `Equal` tolerations for that effect. The other worker
remains available as a control. Decisions apply to the specified replacement
and are advisory. [Kubernetes node selectors](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
and [taints and tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
describe the scheduling rules used in this preview.

| Seeded case | Expected decision |
| --- | --- |
| Matching policy | `ready_for_review` with `policy_matches`. The fresh Ready replacement has the required label and its taint is tolerated. |
| Required label missing | `blocked` with `selector_mismatch`. The replacement is Ready and the other worker has the required label. |
| Untolerated taint | `blocked` with `untolerated_no_schedule`. The Ready replacement has the required label, but its maintenance taint has no matching toleration. |

For the earlier identity check, see the
[Worker Replacement Identity Preview](../k3s-worker-replacement-identity-preview/README.md).

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-replacement-worker-scheduling-policy-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`, and
`"cluster_writes": 0`. The replay reads only fictional fixture data and prints
an advisory report. Keep actual cluster labels, taints, and workload policy
private.
