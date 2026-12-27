# K3s Upgrade Failure Recovery Preview

Review a fictional workload probe after the first worker upgrade. The
[seed](seed.json) supplies one control plane, two workers, a fixed clock, and
an inclusive 60-second freshness limit. The preview checks that the control
plane and first worker report the target version and that the second worker
remains Ready on the prior version. It then reviews the upgraded worker's
own workload probe, with all evidence observed after the first worker upgrade.

| Seeded case | Expected result |
| --- | --- |
| Workload probe passes | The second worker is ready for upgrade review. |
| Workload probe fails and receipt matches | The rollout stays on hold. Recovery is ready for review after the receipt matches the worker, workload, checkpoint ID, and SHA-256 of the fictional checkpoint content. |
| Workload probe fails and checkpoint ID differs | The rollout stays on hold and recovery is blocked. The report identifies the checkpoint ID mismatch even though the reported digest matches. |

The preview only reports advisory decisions from fictional evidence. For the
checks before moving to the next worker, see the
[Rolling Upgrade Readiness Preview](../k3s-rolling-upgrade-readiness-preview/README.md).

## Run offline

Use Linux, Python 3.10+, and `unshare` with user and network namespace support.
From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-upgrade-failure-recovery-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"upgrades_performed": 0`, `"recoveries_performed": 0`, and
`"cluster_writes": 0`. Keep real topology, versions, and recovery data private.
