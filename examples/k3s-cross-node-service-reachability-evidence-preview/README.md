# K3s Cross-Node Service Reachability Evidence Preview

Compare recorded outcomes for a fictional client reaching a Service and reaching
its current backend directly. This follows the
[NetworkPolicy Connection Evidence Preview](../k3s-networkpolicy-connection-evidence-preview/README.md)
and the [Service Named Target Port Evidence Preview](../k3s-service-named-target-port-evidence-preview/README.md).

The [fixture](seed.json) models one observer, a client on one worker, and a
replacement backend on another worker. Both observations must come from the same
expected client and observer, match their respective TCP targets and ports, and
fall inside the post-cutover review window. Observations are fresh through
60 seconds inclusive and must be within five seconds of each other. A response
must identify the current backend Pod, worker, and workload revision.

| Seeded case | Expected decision |
| --- | --- |
| Both paths reach the current backend | `pass`. The direct observation is exactly 60 seconds old and both responses identify the current backend. |
| Service timeout and direct backend response | `service_path_failure`. The comparable direct response narrows where to investigate the Service path. |
| Direct evidence is stale | `hold`. The direct response is 61 seconds old, so the Service timeout cannot be interpreted using that comparison. |

The replay evaluates synthetic records. Use additional evidence to determine
the underlying cause of a Service timeout. Results apply to the fictional
client, backend, ports, and observation window.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run this command from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-cross-node-service-reachability-evidence-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"live_probes_performed": 0`, and `"cluster_writes": 0`.
Keep real endpoint observations, workload identities, and configuration private.
