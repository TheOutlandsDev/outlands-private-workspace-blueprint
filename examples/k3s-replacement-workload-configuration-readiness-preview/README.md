# K3s Replacement Workload Configuration Readiness Preview

Review whether a fictional replacement workload has the required ConfigMap
and Secret keys in its namespace. This advisory check follows the
[Offline Image Readiness Preview](../k3s-replacement-worker-offline-image-readiness-preview/README.md).

The [fixture](seed.json) supplies a control-plane observer, a workload
namespace, required references, and a fixed clock. The replay requires key
presence evidence from the expected observer, at most 60 seconds old and
complete for the workload namespace. It matches each reference by namespace,
object kind, name, and key. The inventory contains fictional names and key
names only. [Kubernetes ConfigMaps](https://kubernetes.io/docs/concepts/configuration/configmap/#using-configmaps)
and [Secrets](https://kubernetes.io/docs/concepts/configuration/secret/#using-secrets)
describe the workload dependencies being modeled.

| Seeded case | Expected decision |
| --- | --- |
| Required references present | `ready_for_review`. Both required keys are present in the workload namespace at the inclusive 60-second boundary. |
| Required Secret key missing | `blocked`. The same-named Secret in a different namespace has the key, but the Secret in the workload namespace lacks it. |
| Stale key-presence snapshot | `hold`. Both required keys are listed, but the snapshot is 61 seconds old. The report leaves key presence unevaluated. |

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-replacement-workload-configuration-readiness-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"live_secret_reads": 0`, and `"cluster_writes": 0`. The replay reads the
fictional fixture and prints an advisory report. Keep real object names,
key names, and values private.
