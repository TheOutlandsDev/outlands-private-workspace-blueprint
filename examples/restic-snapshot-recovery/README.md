# Restic snapshot recovery replay

Back up and restore the fictional Paper Harbor project. The first snapshot
contains a beacon report and a training note. The second snapshot updates the
beacon report and removes the note.

## Run offline

Use Linux, Python 3.10 or later, and `unshare` with unprivileged user and network
namespaces enabled. The replay was verified with
[Restic v0.19.1](https://github.com/restic/restic/releases/tag/v0.19.1).
Use a trusted local Restic executable and verify release checksums if downloading it.

From the Blueprint root, pass the path to that executable.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/restic-snapshot-recovery/replay.py --restic "$(command -v restic)"
```

| Case | Expected result |
| --- | --- |
| Latest snapshot | Restore only the revised `beacon.txt`. Its SHA-256 matches the seed. |
| Original snapshot | Restore the first snapshot by its full ID. Both original file hashes match, including `retired-note.txt`, which was deleted before the second backup. |
| Wrong password | Restic returns exit code 12 and the restore directory stays empty. |

## How it works

The [seed](seed.json) fixes the source text and the expected restore hashes.
The replay creates a temporary local repository with a generated password and
takes two snapshots in timestamp order. It runs `restic check --read-data`
to check the repository, then verifies each successful restore against the
expected path set and file hashes in a new target directory.

Each Restic process receives an explicit scratch repository and password file,
an empty home, and a minimal environment. The replay removes the repository,
password files, and restores when it exits. Output contains case results and
exit codes. This exercises local snapshot recovery for the fictional files.

See the [Restic restore guide](https://restic.readthedocs.io/en/stable/050_restore.html)
and [scripting exit codes](https://restic.readthedocs.io/en/stable/075_scripting.html)
for the upstream commands.
