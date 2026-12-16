# Transfer Manifest Planner replay

Compare two fictional directories before a transfer. The replay lists copy,
skip, and conflict decisions for the source files.

## Run offline

Use Linux and Python 3.10 or later. From the Blueprint root:

~~~sh
python3 -I -B examples/transfer-manifest-planner/replay.py
~~~

| Case | Seeded condition | Expected decision |
| --- | --- | --- |
| New note | The destination has no entry at the source path. | Copy |
| Repeated note | Both files have identical bytes and different modification times. | Skip |
| Ink note | Both files have the same size and relative path, with different SHA-256 hashes. | Conflict |

The [fixture](seed.json) also puts a file only in the destination. That file
stays outside the plan and is included in the unchanged-tree check.

## How it works

The replay uses the Blueprint's
[exact-file manifest scanner](../release-manifest/README.md)
to hash the bounded fixture trees. It compares their entries by relative
path, then by size and SHA-256. Modification times stay outside the copy,
skip, and conflict decision. An occupied directory or a file occupying a
required parent directory also blocks copying.

The planner returns decisions without performing a transfer. The replay
checks both trees again for exact paths and bytes, file modes, modification
times, and inode identity. It removes the temporary fixture directory at
exit. The checked-in seed is the only input.
