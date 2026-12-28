# K3s Replacement Pod EndpointSlice Cutover Preview

Review the Ready backends of a fictional Service after a Pod replacement. This
advisory check follows the
[Replacement Pod Startup and Readiness Preview](../k3s-replacement-pod-startup-and-readiness-preview/README.md).

The [fixture](seed.json) supplies a control-plane observer, two workers, a
Service with `publishNotReadyAddresses: false`, and a fixed clock. The replay
uses a projection of controller-managed EndpointSlices. It requires a complete
capture from the expected observer, taken at or after cutover and at most
60 seconds old. It selects slices by Service namespace and label, verifies
the Service owner UID, and checks explicit `ready`, `serving`, and
`terminating` conditions. It then compares the Ready Pod target references
and worker names against the approved replacement.
[Kubernetes EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)

| Seeded case | Expected decision |
| --- | --- |
| Replacement is the only Ready backend | `ready_for_review`. The intended Pod is Ready at the inclusive 60-second boundary. The previous endpoint is still listed as serving and terminating, with Ready false. |
| Ready endpoint has the wrong Pod UID | `blocked`. The endpoint has the expected Pod name and worker, but its target UID differs from the approved replacement. |
| Slice capture is incomplete | `hold`. The visible slice shows the intended Ready endpoint. The report leaves the full backend set unevaluated. |

For the next step, see
[Service Endpoint Failover Verification](../k3s-service-endpoint-failover-verification/README.md),
which adds a loopback workload identity probe.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-replacement-pod-endpointslice-cutover-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"traffic_probes_performed": 0`, and `"cluster_writes": 0`. The replay reads
fictional input and prints an advisory report. Keep real Service names, Pod
identities, and endpoint inventory private.
