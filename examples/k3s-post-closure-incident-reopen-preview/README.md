# K3s Post-Closure Incident Reopen Preview

Review whether a firing alert supports reopening a fictional incident after the
[Post-Recovery Incident Closure Preview](../k3s-post-recovery-incident-closure-preview/README.md).
The [fixture](seed.json) fixes the closure revision, review time, controller,
expected writer, and accepted checkpoint.

The alert and worker observation must refer to the same incident revision,
recovery, workload and controller. The alert's firing time determines whether
it describes a new event. An alert recorded at the exact closure tick leaves its
ordering unverified. A fresh post-closure firing supports reopen review only
when the expected worker, volume and writer generation report a checkpoint
below the accepted one for that event.

| Seeded case | Expected decision |
| --- | --- |
| New firing with a confirmed checkpoint regression | `reopen_for_review`. The current writer reads back checkpoint 44 after the accepted checkpoint reached 45. |
| Pre-closure firing delivered late | `keep_closed`. Delivery after closure does not make it a new firing. |
| New firing with readback from the former writer | `hold`. A lower checkpoint on the former writer cannot establish that the current writer regressed. |

The preview reads fictional evidence and prints an advisory decision. It makes
no probes, sends no notifications, and changes no incidents, files or cluster
state. Keep real incident records, alert payloads, writer identities and
checkpoint data private.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-post-closure-incident-reopen-preview/replay.py
```

Expect `"result": "PASS"`, unchanged fixture hashes, and zero incident changes,
live probes, notifications or writes.
