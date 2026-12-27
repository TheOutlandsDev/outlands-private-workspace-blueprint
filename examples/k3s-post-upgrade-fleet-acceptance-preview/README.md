# K3s Post-Upgrade Fleet Acceptance Preview

Review the fictional fleet after its final worker upgrade. The [seed](seed.json)
supplies one control plane, two workers, a target version, a fixed clock, and an
inclusive 60-second freshness limit. All three nodes must report Ready at the
target version, and both workers must report that they are schedulable. The
preview then compares the service's complete Ready backend set against the
expected IDs, workers, and rollout revisions. Node and endpoint evidence must
be from after upgrade completion.

| Seeded case | Expected result |
| --- | --- |
| Fleet verified | `ready_for_review`. All three nodes and both workers pass their checks, and the 60-second-old endpoint snapshot contains exactly the two expected Ready backends. |
| Worker still cordoned | `hold`. All nodes are Ready at the target version, but the second worker is unschedulable. The report identifies it and defers the endpoint check. |
| Previous rollout backend still Ready | `blocked`. Both expected backends are Ready, and the snapshot still includes a Ready backend from the prior rollout. The report identifies the extra backend. |

The replay reports advisory decisions from fictional evidence. For handling a
failed workload check during the rollout, see the
[Upgrade Failure Recovery Preview](../k3s-upgrade-failure-recovery-preview/README.md).

## Run offline

Use Linux, Python 3.10+, and `unshare` with user and network namespace support.
From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-post-upgrade-fleet-acceptance-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"upgrades_performed": 0`, `"uncordons_performed": 0`, and
`"cluster_writes": 0`. Keep real topology, installed versions, and endpoint
records private.
