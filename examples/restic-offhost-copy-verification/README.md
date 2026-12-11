# Off-host Restic repository copy verification replay

Create a disposable Restic repository from two fictional Silver Quay files.
Freeze a source manifest, then verify each simulated off-host copy by file
membership, byte count, and SHA-256.

## Run offline

Use Linux, Python 3.10 or later, `unshare` with user and network namespaces
enabled, and a trusted local Restic executable. The replay was verified with
[Restic v0.19.1](https://github.com/restic/restic/releases/tag/v0.19.1).

From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/restic-offhost-copy-verification/replay.py \
  --restic "$(command -v restic)"
```

| Case | Expected result |
| --- | --- |
| Verified copy | Every file matches the source manifest. |
| Incomplete copy | The checker reports exactly one missing data pack. |
| Same-size corruption | A one-byte edit preserves membership and sizes. The checker reports exactly one SHA-256 mismatch. |

## How it works

The [seed](seed.json) pins the input text, snapshot time, and expected
decisions. Restic takes one snapshot and runs [`check --read-data`](https://restic.readthedocs.io/en/stable/045_working_with_repos.html)
on the disposable source. The replay removes its temporary password file
before building the manifest and checking any copies. Fresh encryption makes
the repository names and hashes vary between runs. The three expected
decisions stay fixed.

The checker streams every regular file, compares relative paths, sizes, and
SHA-256 values, and rejects unexpected files or non-regular entries. The source
manifest stays fixed, and the replay verifies that none of the cases changed the
source. All repositories and the generated key material stay in temporary
storage and are removed at exit. The exercise uses no remote service or real
repository, credentials, or transfer logs.

This checks byte-for-byte agreement with a known source manifest for a
quiescent copy. Practice restoring a snapshot separately with the
[Restic snapshot recovery replay](../restic-snapshot-recovery/README.md).
