# K3s Service DNS Resolution Evidence Preview

Compare captured DNS A answers from two fictional clients against a
single-stack IPv4 Service's current ClusterIP. This advisory check follows the
[Internal Service Traffic Policy Preview](../k3s-internal-service-traffic-policy-preview/README.md).
[DNS for Kubernetes Services and Pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/#a-aaaa-records)

The [fixture](seed.json) supplies a control-plane snapshot, a fictional fully
qualified Service name, and a fixed clock. The replay checks one observation
per client for that name and record type. The Service and client evidence must
be from the current address window and at most 60 seconds old. The replay
compares each complete, successful answer set with the current ClusterIP.

| Seeded case | Expected decision |
| --- | --- |
| Both workers match | Both clients `pass`. Their A answers match the current ClusterIP at the inclusive 60-second boundary. |
| One worker returns a different address | The client with the fresh mismatched answer is `blocked`. The peer passes. |
| One otherwise matching observation is stale | The client with the 61-second-old observation is on `hold`. The peer passes. |

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-service-dns-resolution-evidence-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"live_dns_queries": 0`, and `"cluster_writes": 0`. The report compares
fictional records. Keep real names, addresses, and resolver observations
private.
