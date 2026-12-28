# K3s Ingress Route Evidence Preview

Compare a captured HTTP route with the expected Service and current workload
after a fictional cutover. This follows the
[Cross-Node Service Reachability Evidence Preview](../k3s-cross-node-service-reachability-evidence-preview/README.md).

The [fixture](seed.json) models one observer, one hostname and exact path, and
an expected Service identified by namespace, name, and port. The route and
direct Service observations must be at or after the cutover, no more than
60 seconds old, and no more than five seconds apart. The direct Service must
have returned HTTP 200 with the current workload identity. A passing route
also targets that Service and returns the expected workload identity.

| Seeded case | Expected decision |
| --- | --- |
| Route and response match | `pass`. The route was observed at cutover, exactly 60 seconds before review. Both responses identify the current workload. |
| Route targets the wrong Service | `blocked`. The intended Service is healthy, but the captured route points to a different Service. |
| Route capture predates cutover | `hold`. A matching route from one second before cutover is too old to establish the current routing decision. |

This replay compares synthetic observations for a single exact host and path.
It leaves ingress controller behavior, TLS, and live client acceptance to
separate verification.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-ingress-route-evidence-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"live_requests_performed": 0`, and `"cluster_writes": 0`.
Keep real hostnames, routing observations, and workload identities private.
