# Code Atlas scoped scan and refresh

Build a local catalog for the fictional Paper Kite project, then check how it
responds to an edit, a deletion, and a link outside the selected root.

## Prepare the public scanner

Use Linux with `/proc`, Python 3.10 or later, Git, and `unshare` with
unprivileged user and network namespaces enabled. Download the public Code
Atlas source once, into a sibling directory of the Blueprint checkout.
Run these commands from the Blueprint root.

```sh
git clone --depth 1 --branch v0.1.3 https://github.com/TheOutlandsDev/code-atlas.git ../code-atlas-v0.1.3
git -C ../code-atlas-v0.1.3 rev-parse HEAD
```

The revision should be `8d94b04383917d7fc1b13ca6838f12f272eb3fea`.
The replay verifies the exact bytes of the setup helper, scanner, and policy
template before copying them into scratch space.
[Code Atlas v0.1.3 source and license](https://github.com/TheOutlandsDev/code-atlas/tree/8d94b04383917d7fc1b13ca6838f12f272eb3fea)

## Run offline

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/code-atlas-scan-refresh/replay.py ../code-atlas-v0.1.3
```

| Case | Expected result |
| --- | --- |
| First scan | The catalog lists exactly `fold.py` and `tail.py` under Paper Kite, with the expected project fingerprint. |
| Refresh | Editing `fold.py` changes the fingerprint with both paths present. Deleting `tail.py` leaves only `fold.py` and changes the fingerprint again. |
| Scope | A symlink points to deliberately invalid Python outside the selected root. The scanner records one exclusion, the source list and fingerprint stay the same, and static syntax errors stay at zero. |

The [seed](seed.json) supplies the exact UTF-8 source text. The replay calls
the public setup and scan entry points with one generated root, a fresh home,
and separate temporary state. It checks the catalog after each scan and
prints case results without absolute paths or raw catalog entries.

Code Atlas v0.1.3 reports a project fingerprint over the scanned files'
relative paths, sizes, modification times, and inode numbers. The replay
derives the expected fingerprint from the files it generated. Fingerprints
can differ between runs because the scratch file metadata can differ.
The replay removes the scratch directory on exit and requires no VS Code,
project dependencies, or execution of the generated Python files.
