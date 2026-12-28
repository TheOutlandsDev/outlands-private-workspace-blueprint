# K3s Scheduled Backup Ownership Handoff Preview

Review who owns the next recurring backup after a fictional writer handoff.
The [Post-Failback Backup Verification Drill](../k3s-stateful-post-failback-backup-verification-drill/README.md)
verifies one backup by restoring it. This preview checks that one backup path
is enabled for the next run and points at the current writer's volume and
generation.

The [fixture](seed.json) fixes the review time, scheduled run, fictional
controller, and two workers. Both observations must describe the same recovery,
workload, schedule, and run slot. They must be captured after or at handoff and
within the freshness limit. To pass, the current path must be enabled and the
former path disabled with no backup job still running.

| Seeded case | Expected decision |
| --- | --- |
| Only the current path is enabled | `pass`. The next run is ready for review. |
| Former-path evidence is stale | `hold`. The report cannot establish whether that path is stopped. |
| Both paths are enabled for the same run | `blocked`. Review the two enabled backup paths before the scheduled run. |

The preview reads declared fictional evidence and prints an advisory report.
It starts no jobs and changes no schedules, backups, files, or cluster state.
Keep real schedule records, workload identities, backup data, and volume
identities private.

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-scheduled-backup-ownership-handoff-preview/replay.py
```

Expect `"result": "PASS"`, unchanged fixture hashes, and zero jobs started,
schedule changes, live backups, or writes.
