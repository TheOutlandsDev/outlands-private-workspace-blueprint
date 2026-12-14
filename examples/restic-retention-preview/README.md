# Restic snapshot retention preview

Preview a proposed retention policy for four fictional Lantern Quay snapshots.
The replay checks which snapshots Restic would keep or remove, and rejects a
proposal that would remove the fixture's designated recovery point.

## Run offline

Use Linux, Python 3.10 or later, and `unshare` with user and network namespaces.
The replay was verified with
[Restic v0.19.1](https://github.com/restic/restic/releases/tag/v0.19.1).
From the Blueprint root, use a trusted local Restic executable.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/restic-retention-preview/replay.py --restic "$(command -v restic)"
```

| Case | Expected preview |
| --- | --- |
| Keep the latest two | Scope the policy to the first host. Keep `a2` and `a3` and mark `a1` for removal. |
| Preserve the other host | Preview both host/path groups. The first host has the same result and the second host keeps its sole snapshot, `b1`. |
| Protect a recovery point | Keeping just one per group would remove `a2`. The replay rejects that preview because `a2` is the designated recovery point. A rejected proposal is the expected result for this case. |

## How it works

The [seed](seed.json) freezes the snapshot order, fictional host labels, expected
keep and remove lists, and recovery point. The replay uses the same source path
for both hosts. Restic's
[retention preview](https://restic.readthedocs.io/en/stable/060_forget.html#removing-snapshots-according-to-a-policy)
uses `forget --dry-run --json` with explicit host and path grouping.
The replay checks the full snapshot inventory before and after every preview,
including snapshot IDs and metadata. It prints only fictional labels and counts.

The repository, generated password, empty home, and source file all live in one
temporary directory. The replay always passes its own repository and password
file to Restic and deletes the scratch directory on exit.
