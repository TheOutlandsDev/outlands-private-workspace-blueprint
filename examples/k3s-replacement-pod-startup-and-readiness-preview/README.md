# K3s Replacement Pod Startup and Readiness Preview

Review the intended replacement Pod before checking its service endpoint.
The [fixture](seed.json) describes a fictional control-plane observer, the
replacement worker, and a peer worker with the previous Pod. It uses a fixed
clock and records one application container per Pod.

The replay matches the workload namespace, intended Pod UID, and replacement
worker UID. Observations must come from the expected observer at or after the
replacement begins, with a maximum age of 60 seconds. It checks the selected
container's startup status and the Pod Ready condition. A recent
`CrashLoopBackOff` waiting reason for that container blocks readiness review.
[Kubernetes Pod lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
and [readiness probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/#readiness-probe)
describe the status signals used here.

| Seeded case | Expected decision |
| --- | --- |
| Replacement started and Ready | `ready_for_review`. The intended Pod is Running, its application container has started, and its Pod Ready condition is true at the inclusive 60-second boundary. |
| Replacement Running with Ready false | `hold`. The application container has started, and the Pod Ready condition is false. |
| Replacement container in restart backoff | `blocked`. The intended container is Waiting with reason `CrashLoopBackOff`. The previous Pod on the peer worker remains Ready. |

This advisory check follows the
[Configuration Readiness Preview](../k3s-replacement-workload-configuration-readiness-preview/README.md).
The [Service Endpoint Failover Verification](../k3s-service-endpoint-failover-verification/README.md)
covers the next check for service traffic.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-replacement-pod-startup-and-readiness-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"restarts_performed": 0`, and `"cluster_writes": 0`. Observed restart counts
are fictional inputs. Keep real Pod and worker identities and status records
private.
