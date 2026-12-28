# K3s Post-Recovery Stability Window Preview

Review a two-minute observation window after the
[Stateful Recovery Handoff Drill](../k3s-stateful-recovery-handoff-drill/README.md).
The [fixture](seed.json) sets a fixed review time, one fictional controller, and
two fictional workers. The verifier checks the recovery, workload, lineage,
writers, volumes and generations before using an observation.

The complete window requires readback at minutes 0, 1, and 2. Checkpoints must
include the cutover checkpoint and must not regress. Each accepted observation
must show the former writer fenced and report zero accepted writes from that
writer during the window so far. Credible evidence of a former-writer write at
any point inside the window blocks the review.

| Seeded case | Expected decision |
| --- | --- |
| Complete stable window | `pass`. Checkpoints 45, 46, and 47 match the expected writer and the former writer stays fenced. |
| Missing middle observation | `hold`. The two endpoint observations leave minute 1 unverified. |
| Former writer accepted a write | `blocked`. The minute-1 write blocks review even with a healthy final sample. |

The preview evaluates recorded observations and reports an advisory decision.
It makes no probes, sends no notifications, and changes no incidents, files, or
cluster state. Keep real topology, checkpoint data, service identities, and
receipts private.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-post-recovery-stability-window-preview/replay.py
```

Expect `"result": "PASS"`, unchanged fixture hashes, and zero live operations.
