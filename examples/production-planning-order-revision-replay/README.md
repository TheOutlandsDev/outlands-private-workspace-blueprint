# Production Planning Workbench Order Revision replay

Run the public Production Planning Workbench CLI with its fictional workshop
fixtures. The replay checks the saved project revision and the order's row
version independently.

| Seeded case | Expected result |
| --- | --- |
| Valid update | Order `sample-order-002` rises from 50 to 60 units at row version 2. Total remaining demand goes from 160 to 170. One revision is appended and the original snapshot stays byte-identical. |
| Stale project revision | Submit a version 3 order against the first project revision. The CLI returns `REVISION_CONFLICT`. |
| Conflicting order version | Submit a different quantity at row version 2 against the latest project revision. The pinned CLI returns `OPERATION_REFUSED` for this seeded conflict. |

Both rejected commands exit with status 2 and preserve the latest plan,
revision history and SQLite bytes. The replay uses fictional orders and does
not reserve lots or authorize shipments.

[![OUTLANDS Order Revision evidence showing the fictional 50-to-60 update and two rejected edits](../../assets/order-revision-50-to-60-branded.jpg)](../../assets/order-revision-50-to-60-branded.jpg)

*The offline CLI replay increased the fictional order from 50 to 60 units and
remaining demand from 160 to 170. Both rejected edits left the SQLite database
byte-for-byte unchanged.*

## Prepare the public inputs

Use CPython 3.12 with `venv` and `pip` on Linux x86-64 with glibc. The
preparation step downloads the public source and hash-locked wheels. Use a
fresh directory outside the Blueprint checkout.

```sh
prep="$(mktemp -d)"
pin='4c97d9e74bd20bd5607cd76915e4c563b178cb31'
mkdir "$prep/source" "$prep/wheels"
curl -qfsSL "https://codeload.github.com/TheOutlandsDev/outlands-public-tools/tar.gz/$pin" \
  -o "$prep/workbench.tar.gz"
tar -xzf "$prep/workbench.tar.gz" -C "$prep/source" --strip-components=3 \
  "outlands-public-tools-$pin/systems/production-planning-workbench"
python3.12 -I -m pip --isolated download --index-url https://pypi.org/simple \
  --only-binary=:all: --require-hashes --dest "$prep/wheels" \
  -r "$prep/source/requirements.txt"
```

## Run offline

From the Blueprint root, use `unshare` with user and network namespace support:

```sh
TMPDIR=/dev/shm unshare --user --map-root-user --net \
  python3.12 -I -B examples/production-planning-order-revision-replay/replay.py \
  --workbench-dir "$prep/source" --wheelhouse "$prep/wheels"
```

Expect `"result": "PASS"`. The replay verifies the 22 pinned source files,
installs the five locked dependencies from the wheel directory with package
indexes disabled, and runs the real CLI. It checks source and fixture hashes
and removes the disposable SQLite workspace, runtime and virtual environment.
The prepared public inputs stay in `prep`.
