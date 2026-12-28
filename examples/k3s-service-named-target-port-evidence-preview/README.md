# K3s Service Named Target Port Evidence Preview

Compare a fictional Service's named TCP `targetPort` with the numeric backend
port published for each Ready Pod. This advisory check follows the
[Service DNS Resolution Evidence Preview](../k3s-service-dns-resolution-evidence-preview/README.md).

The [fixture](seed.json) supplies a fictional control plane, a ClusterIP
Service, one Ready endpoint per worker, and a fixed clock. The replay checks a
complete Service slice capture from the expected observer. The capture must be
from the current rollout and at most 60 seconds old. It selects each
EndpointSlice port by Service port name and protocol, then resolves the named
`targetPort` in the referenced Pod's captured container ports. The Pod UID,
namespace, and worker must agree with the endpoint evidence.
[Kubernetes Service port definitions](https://kubernetes.io/docs/concepts/services-networking/service/#port-definitions)
and the [EndpointSlice API](https://kubernetes.io/docs/reference/kubernetes-api/discovery/endpoint-slice-v1/)
describe these fields.

| Seeded case | Expected decision |
| --- | --- |
| Per-Pod ports match | `pass`. The same target port name resolves to 8080 on one Pod and 8081 on the other. Both published numbers match at the inclusive 60-second boundary. |
| One published port differs | `blocked`. The second Pod declares 8081 and its EndpointSlice publishes 8080 in a fresh capture. The first worker passes. |
| One captured declaration is missing | `hold`. The second EndpointSlice publishes 8081 and the Pod capture omits its port declarations. The first worker passes. |

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-service-named-target-port-evidence-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"traffic_probes_performed": 0`, and `"cluster_writes": 0`. The report checks
the published mapping against captured declarations. Keep actual Service
names, Pod identities, and port inventories private.
