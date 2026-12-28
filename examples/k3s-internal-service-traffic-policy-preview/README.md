# K3s Internal Service Traffic Policy Preview

Review which Ready backends are eligible for a client on each of two
fictional workers. This advisory check follows the
[Replacement Pod EndpointSlice Cutover Preview](../k3s-replacement-pod-endpointslice-cutover-preview/README.md).

The [fixture](seed.json) models a ClusterIP Service with an explicit
`internalTrafficPolicy`. It supplies a complete snapshot of non-terminating
endpoints with explicit Ready conditions, collected by a fictional control
plane at or after cutover and within 60 seconds of the fixed clock. `Cluster`
considers Ready endpoints across workers. `Local` requires a Ready endpoint
on the client's worker. A Ready endpoint with missing `nodeName` leaves
locality unverified for a client with no confirmed local backend.
[Kubernetes Service Internal Traffic Policy](https://kubernetes.io/docs/concepts/services-networking/service-traffic-policy/)

| Seeded case | Expected decision |
| --- | --- |
| `Cluster` with one Ready backend | Both clients are `eligible` at the inclusive 60-second boundary. |
| `Local` with one Ready backend | The client on the replacement worker is `eligible`. The peer client is `blocked` because it has no local Ready backend. |
| `Local` with unknown backend placement | Both clients are on `hold`. The Ready endpoint has no `nodeName`, so the replay leaves local eligibility unresolved. |

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-internal-service-traffic-policy-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"traffic_probes_performed": 0`, and `"cluster_writes": 0`. The report describes
policy eligibility using fixture data. Keep real Service and node names,
policies, and endpoint observations private.
