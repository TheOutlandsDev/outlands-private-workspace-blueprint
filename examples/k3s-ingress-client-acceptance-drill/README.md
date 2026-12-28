# K3s Ingress Client Acceptance Drill

Replay a client-side acceptance decision after a fictional HTTPS cutover. This
follows the [Ingress Route Evidence Preview](../k3s-ingress-route-evidence-preview/README.md)
and the [TLS Certificate Rotation Evidence Preview](../k3s-ingress-tls-certificate-rotation-evidence-preview/README.md).

The [fixture](seed.json) fixes the clock, hostname, path, and expected ingress
address for each of two fictional clients. DNS, TLS, and HTTP observations must
share the same client, attempt ID, hostname, and cutover ID. Their timestamps
must follow DNS, TLS, then HTTP order and fall within the inclusive 60-second
review window after the cutover. The recorded DNS answer and both peer addresses
must agree. The accepted result has the intended address and certificate
revision, then HTTP 200 with the current workload identity.

| Seeded case | Expected decision |
| --- | --- |
| Both clients reach the current workload | `pass`. Both complete attempts match the expected ingress, certificate revision, and workload. |
| One client receives the previous workload | `blocked`. Its DNS and TLS evidence match, but HTTP 200 carries the prior workload identity. |
| One client's HTTP record belongs to another attempt | `hold`. Fresh records from different attempts cannot establish a complete client result. |

A verified mismatch blocks the drill. If no mismatch is established, incomplete
evidence holds it and every expected client must pass for acceptance. The
fixture uses documentation addresses and fictional revision labels. Treat
live certificate validation and client acceptance as separate checks.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run this command from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-ingress-client-acceptance-drill/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`, and zero for
`dns_queries`, `tls_connections`, `http_requests`, and `cluster_writes`.
Keep real client records, addresses, hostnames, and certificates private.
