# K3s Stateful Recovery Time Acceptance Drill

Measure how long a fictional stateful workload takes to become usable after
a disruption. This follows the
[Stateful Recovery Point Selection Preview](../k3s-stateful-recovery-point-selection-preview/README.md),
which compares verified checkpoint coverage with the allowed data-loss window.

The [fixture](seed.json) uses a fictional controller, two workers, an expected
client, and a five-minute recovery-time objective. The drill requires a
complete client capture covering the period from disruption through its
recorded end. The readiness record and successful readback must identify the
same recovery, observer, and replacement worker, workload, Pod, and volume. Only a
read of the expected checkpoint by the expected client, at or after Ready
and within the capture, counts toward acceptance.

Elapsed time runs from the recorded disruption to the earliest qualifying
readback, independent of the order of records in the fixture. Missing
or mismatched evidence holds the decision.

| Seeded case | Expected decision |
| --- | --- |
| First verified readback is at the five-minute target | `pass`. The replacement reports Ready after two minutes and the earliest qualifying readback is at 300 seconds. |
| Replacement is Ready but client readback is late | `blocked`. Ready was recorded after two minutes and a failed client attempt followed. The first qualifying readback is at 360 seconds. |
| The readback comes from the former workload | `hold`. The evidence does not establish when the replacement was usable. |
| The expected checkpoint is read from a different volume | `hold`. The read matches the expected client and Pod, but the reported volume differs from the verified replacement volume. |

The drill compares fictional evidence. Keep real incident timestamps, client
records, workload identities, and checkpoint data private.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-stateful-recovery-time-acceptance-drill/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`, and zero for
`live_probes`, `live_restores`, and `cluster_writes`.
