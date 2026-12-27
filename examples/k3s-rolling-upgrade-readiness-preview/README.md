# K3s Rolling Upgrade Readiness Preview

Review the order of a fictional K3s upgrade across one control plane and two
workers. The [K3s manual upgrade guide](https://docs.k3s.io/upgrades/manual)
places server upgrades before agent upgrades. This preview also checks that
the control plane and each preceding worker report the target version and
fresh Ready evidence before the next worker is ready for review.

The [seed](seed.json) supplies a fixed clock, an inclusive 60-second freshness
limit, a target version, and an ordered pair of workers. The versions and node
observations are illustrative. The result is an advisory gate for the next
worker. Use the upgrade guide for supported version transitions and operational
requirements.

| Seeded case | Expected result |
| --- | --- |
| Prior nodes verified | `ready_for_review`. The control plane and first worker report the target version and are Ready. The first worker's observation is 60 seconds old. |
| Prior worker evidence stale | `hold`. The first worker reports the target version, but its Ready observation is 61 seconds old. The replay identifies the first worker as the prerequisite to refresh. |
| Control plane on the old version | `blocked`. The plan proposes the first worker while the freshly observed controller still reports the old version. |

For additional checks after an individual worker's maintenance, see the
[Worker Return-to-Service Preview](../k3s-worker-return-to-service-preview/README.md).

## Run offline

Use Linux, Python 3.10+, and `unshare` with user and network namespace support.
From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-rolling-upgrade-readiness-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"upgrades_performed": 0`, and `"cluster_writes": 0`. The replay reads the
fictional fixture and prints JSON. Keep real topology, version inventory,
and cluster configuration private.
