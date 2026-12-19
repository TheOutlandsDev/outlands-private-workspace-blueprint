# Coding Jobs Activation Recovery replay

Recover a fictional install attempt that stopped before recording its outcome.
Run from the Blueprint root on Linux with Python 3.10+ and its SQLite module.

```sh
python3 -I -B examples/coding-jobs-activation-recovery/replay.py
```

| Seeded case | Expected result |
| --- | --- |
| Stop before activation | The approved baseline is still active. Record the interrupted attempt with zero completion receipts. |
| Stop after activation | The active files match the approved candidate. Record one completion receipt. A second recovery leaves the ledger at one receipt. |
| Conflicting evidence | A same-size edit changes an active file's hash. Record a hold with zero completion receipts. Preserve the edit and active pointer. |

The installer child commits an intent for the job and both manifest digests.
It then exits at the seeded boundary. Separate recovery processes reopen the
same SQLite ledger. Each verifies the active pointer, the corresponding
manifest digest, and the exact active files before writing a decision.
The decision is stored once per job in a SQLite transaction. Later recovery
calls preserve that recorded outcome.

The [seed](seed.json) uses the fictional files, manifests, and pointer switch
from the [multi-file rollback replay](../coding-jobs-multifile-rollback/README.md).
All cases run in disposable directories, and recovery changes only the
ledger. This exercises installer process exit with a single writer on one
filesystem. Power loss and concurrent release writers are outside its scope.
