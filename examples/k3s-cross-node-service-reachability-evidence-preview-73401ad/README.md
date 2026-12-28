# K3s Cross-Node Service Reachability Evidence Preview (73401ad baseline)

This comparison preserves the replay and fixture from the pinned candidate.
See the [current Blueprint preview](../k3s-cross-node-service-reachability-evidence-preview/README.md)
for the version introduced in PR #242.

Compare two recorded TCP outcomes from the same fictional client Pod. One
observation targets a ClusterIP Service. The other targets its single Ready
backend Pod on another worker. This follows the
[NetworkPolicy Connection Evidence Preview](../k3s-networkpolicy-connection-evidence-preview/README.md).

The [fixture](seed.json) supplies a fixed clock, the current Service and backend
identities, and paired observations. Each observation must come from the
expected observer and the same client Pod on the same worker. Its target UID,
address, and port must match the current Service or backend record. A successful
observation must identify the current backend as the responder. Evidence must
fall within the review window and be at most 60 seconds old.

| Seeded case | Expected decision |
| --- | --- |
| Service and direct backend both respond | `pass`. Both observations are attributed to the current backend at the inclusive 60-second boundary. |
| Service connection fails and the direct backend responds | `investigate_service_path`. Valid paired evidence shows a difference worth investigating along the Service path. |
| Direct backend evidence is stale | `hold`. The Service result is fresh, but the direct observation is 61 seconds old. |

The difference is an advisory signal from this fixture. Identifying a root
cause or establishing live reachability would require separate evidence.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

~~~sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-cross-node-service-reachability-evidence-preview-73401ad/replay.py
~~~

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"traffic_probes_performed": 0`, and `"cluster_writes": 0`. Keep real addresses
and workload identities private.
