# Coding Jobs approval, install, and rollback

Run this fictional patch through approval, installation, and rollback. The job
changes the separator in the Copper Finch slug from an underscore to a hyphen.

![OUTLANDS Coding Jobs tab showing the fictional Copper Finch rollback and two rejected cases](../../assets/coding-jobs-copper-finch.jpg)

*The branded Coding Jobs tab in an isolated Open WebUI. The evidence card
shows the results of this fictional replay.*

Run the replay from the Blueprint root with Python 3.10 or later and Git on a
standard system path.

```sh
python3 -I -B examples/coding-jobs-rollback/replay.py
```

The replay checks [three fixed outcomes](fixtures/expected.json) and exits
nonzero on a mismatch. It uses temporary directories and runs without network
access or model dependencies.

| Seeded case | Expected result |
| --- | --- |
| Approved patch | The slug changes from `copper_finch` to `copper-finch`. Rollback brings back the original slug and all baseline file hashes. |
| Changed patch | A patch changed after approval is rejected before any checkout write. |
| Stale checkout | A source edit made after approval is preserved, and the install is rejected. |

## How it works

The [fictional approval](fixtures/approval.example.json) pins SHA-256 hashes for
the [original source](fixtures/slug.py), [patch](fixtures/slug-separator.patch),
and expected installed source. The replay checks the patch and checkout hashes
before staging the patch with Git. It verifies the resulting source and checks
the original again before atomically replacing the file. Before rollback it
checks both the installed source and the saved baseline. Each case owns its
temporary checkout and runs with a single writer.

The approval is a trusted test fixture. It demonstrates hash binding and
rollback for one file. Operator identity, signed receipts, multi-file
transactions, and concurrent writers are outside the replay's scope. The
[Coding Jobs Receipt Replay](https://github.com/TheOutlandsDev/coding-jobs-receipt-replay)
covers receipt matching and approvals copied from a different job.
