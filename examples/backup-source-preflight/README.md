# Backup source preflight replay

Check that a backup is about to read the intended mounted export. The replay
uses fictional Linux mount records, creates files only inside a temporary
directory, and records whether a test backup callback would be invoked.

From the Blueprint root, run with Python 3.10 or later.

```sh
python3 -I -B examples/backup-source-preflight/replay.py
```

The command runs offline and exits nonzero when a case differs from the
[seeded expectations](fixtures/seed.json).

| Case | Preflight result | Backup calls |
| --- | --- | --- |
| Ready source | `READY`. The expected mounts, marker, and a nonempty payload match. | 1 |
| Wrong mount | `HOLD`. The export path has the marker and payload, but its mount identity differs. | 0 |
| Empty export | `HOLD`. The expected mounts and marker match, but the marker is the only file. | 0 |

## How it works

The replay compares the parent and export targets, filesystem roots, device,
filesystem type, and source against an expected fixture. It also checks that
the export record names the expected parent mount. A missing or ambiguous
record holds the run. The gate then requires the exact marker and at least one
nonempty regular file other than the marker.

The [ready mount records](fixtures/ready.mountinfo) and
[wrong mount records](fixtures/wrong.mountinfo) use the Linux mountinfo format.
Both include an escaped space in the target path. The mount records are fixed
inputs and the file checks run against an independent scratch directory. See
the [Linux mountinfo reference](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html)
for the field definitions.

The replay measures the preflight decision and the test callback count. Backup
completion and restore evidence are separate checks.
