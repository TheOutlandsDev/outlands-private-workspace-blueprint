# K3s Worker Replacement Identity Preview

Review a fictional worker replacement using its Kubernetes Node UID. A
replacement can reuse a node name, while its UID identifies the specific Node
object. The [seed](seed.json) declares the retired UID, the expected
replacement UID, the replacement time, and a fixed clock. The control plane and
second worker serve as healthy peers in every case.

The preview checks the target name, identity, observation age, and Ready status.
It requires evidence taken at or after replacement, no more than 60 seconds old,
and at or before the fixed clock. A positive result is advisory.

| Seeded case | Expected decision |
| --- | --- |
| Approved replacement is Ready | `ready_for_review` with `approved_replacement_ready`. Its Ready observation is exactly 60 seconds old. |
| Cached Ready observation has the retired UID | `hold` with `retired_identity`. Its old Ready condition cannot satisfy the replacement check. |
| Fresh Ready observation has a third UID | `blocked` with `unexpected_identity`. The observed UID differs from the approved replacement UID. |

See [Kubernetes object names and IDs](https://kubernetes.io/docs/concepts/overview/working-with-objects/names/)
for the UID and name distinction. For a worker that is returning with its existing
identity, see the [Worker Return-to-Service Preview](../k3s-worker-return-to-service-preview/README.md).

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-worker-replacement-identity-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`, and
`"cluster_writes": 0`. The replay reads only the fictional seed for its input.
Keep real node identities, observations, and kubeconfig files private.
