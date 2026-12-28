# K3s Post-Recovery Incident Closure Preview

Review whether a fictional incident is ready for closure after the
[Post-Recovery Stability Window Preview](../k3s-post-recovery-stability-window-preview/README.md).
The [fixture](seed.json) supplies a fixed review time, a fictional controller
and two workers, the current incident revision, and the expected reviewer.

Stability evidence must match the recovery and the two writer identities.
The alert snapshot must be fresh and captured at or after the stability window
ended. Every required recovery alert must be explicitly resolved in the
snapshot. Approval must come from the expected reviewer, name the current
incident revision and the exact stability and alert receipts, and remain valid
at review time.

| Seeded case | Expected decision |
| --- | --- |
| Matching evidence and current approval | `pass`. The incident is ready for operator closure review. |
| Approval names the previous incident revision | `hold`. The current revision needs approval. |
| A fresh snapshot shows a required alert still firing | `blocked`. The report names the firing alert. |

The preview reads fictional receipts and reports an advisory decision. It does
not close incidents, send notifications, or modify files or cluster state.
Keep real alert payloads, approvals, incident records, and topology private.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-post-recovery-incident-closure-preview/replay.py
```

Expect `"result": "PASS"`, unchanged fixture hashes, and zero incident closures,
notifications, or live writes.
