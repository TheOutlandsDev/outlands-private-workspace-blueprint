# Coding Jobs multi-file install and rollback replay

Stage two approved changes for a fictional Finch Dispatch release and
activate the complete version with one pointer update. Run from the Blueprint
root with Python 3 on Linux.

```sh
python3 -I -B examples/coding-jobs-multifile-rollback/replay.py
```

| Seeded case | Expected result |
| --- | --- |
| Install and roll back | Only the baseline is active while files are being staged. Both changes become active together. Rollback restores all three baseline hashes, including the unchanged notice. |
| Interrupt staging | Stop after the first staged file. The active release and its hashes stay intact, and the incomplete staging directory is removed. |
| Detect installed drift | Make a same-size change to one installed file. Rollback refuses the hash mismatch and preserves the active pointer and the edit. |

The [fixture](seed.json) freezes the trusted approval's file lists and hashes
for both releases. The replay uses the [exact-file verifier](../release-manifest/README.md)
to check the complete staged directory before activation. It verifies both the
current candidate and the saved baseline before rollback.

Each case owns one temporary directory on a single filesystem. One writer
moves a relative symlink with atomic rename. Readers resolve that pointer
once and read all required files from the resolved version directory. The
replay leaves each version in place until case cleanup. The checks cover this
single-writer pointer switch and ordinary staging failures. Power-loss
durability and concurrent changes are outside the replay's scope.
