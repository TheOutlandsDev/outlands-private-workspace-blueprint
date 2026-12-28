# K3s Ingress TLS Certificate Rotation Evidence Preview

Review whether two fictional ingress instances report the expected certificate
revision for one hostname after a rotation. This follows the
[Ingress Route Evidence Preview](../k3s-ingress-route-evidence-preview/README.md).

The [fixture](seed.json) fixes the review clock, hostname, observer, instance
set, and previous and expected certificate revisions. Each instance needs
exactly one observation from the expected observer for that hostname.
Observations must be at or after rotation, at or before review, and no more
than 60 seconds old. A fresh observation of the previous revision blocks the
decision. All instances need fresh evidence of the expected revision to pass.
Missing, ambiguous, or stale evidence holds the decision when no instance has
confirmed the previous revision.

| Seeded case | Expected decision |
| --- | --- |
| Both instances report the new revision | `pass`. The older observation is exactly 60 seconds old. |
| One instance reports the previous revision | `blocked`. That instance is still reporting the former revision inside the review window. |
| One instance has a stale observation | `hold`. Its observation is 61 seconds old, so the fleet-wide rotation remains unverified. |

The replay uses fictional revision labels and recorded metadata only. Treat
certificate trust, validity, and live TLS acceptance as separate checks.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run this command from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-ingress-tls-certificate-rotation-evidence-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"tls_connections": 0`, and `"cluster_writes": 0`.
Keep real hostnames, certificates, and keys private.
