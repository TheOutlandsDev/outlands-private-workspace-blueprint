# K3s Replacement Worker Offline Image Readiness Preview

Review whether the approved replacement worker already has a fictional
workload's pinned image for its platform. The [fixture](seed.json) supplies a
control plane, two workers, and a fixed clock. It models a workload set to
`imagePullPolicy: Never`, which requires a local image for startup.
[Kubernetes image pull policy](https://kubernetes.io/docs/concepts/containers/images/#image-pull-policy)

The replay checks the target worker's UID and requires a complete cache
inventory from the replacement window, at most 60 seconds old. It compares
the workload's repository, manifest digest, and platform with the target
inventory. The other worker serves as a control. This advisory check follows
the [Resource Fit Preview](../k3s-replacement-worker-resource-fit-preview/README.md).
The [OCI Image Archive Verification replay](../oci-image-archive-verification/README.md)
covers archive contents and integrity separately.

| Seeded case | Expected decision |
| --- | --- |
| Pinned image present | `ready_for_review`. The approved replacement's complete inventory is 60 seconds old and contains the exact image and platform. |
| Older digest on target | `blocked`. The complete target inventory contains an older digest for the same repository. The other worker has the required image. |
| Stale target inventory | `hold`. The target inventory lists the required image but is 61 seconds old. The report leaves image presence unevaluated. |

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-replacement-worker-offline-image-readiness-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"image_pulls_performed": 0`, and `"cluster_writes": 0`. The replay reads
fictional inventory records and prints an advisory report. Keep real cache
inventories, registries, and image references private.
