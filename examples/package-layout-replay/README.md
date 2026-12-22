# Package Layout Checker replay

Check three fictional packages with the published Package Layout Checker.
The shared manifest declares a README and a Python module. The module
must parse as valid Python and stay clear of the fictional draft marker.

| Seeded case | Expected CLI result |
| --- | --- |
| Valid package | Exit 0. Both declared files pass, including the Python syntax check. |
| Missing README | Exit 1. `README.md` reports `MISSING`. The Python row passes. |
| Draft marker | Exit 1. `src/demo.py` reports `FORBIDDEN_LITERAL`. Its syntax passes, and the report omits the matched text and source. |

## Prepare the public release

Use Linux, Python 3.12 through 3.15, `unshare`, and `ip`. Download
`package-layout-checker-0.1.0.zip` before going offline. The replay verifies
the published SHA-256 and extracts the two runtime scripts and the license
into scratch. [Package Layout Checker 0.1.0](https://github.com/TheOutlandsDev/outlands-public-tools/releases/tag/package-layout-checker-v0.1.0)

## Run offline from the Blueprint root

Set `layout_zip` to the downloaded archive and `layout_python` to the path
to the selected Python executable.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec "$1" -I -B examples/package-layout-replay/replay.py --checker-zip "$2"
' sh "$layout_python" "$layout_zip"
```

Expect `result: PASS` for the replay, including the two expected CLI
findings. The valid Python fixture would raise if executed. The replay
compares paths, file bytes, modes, inode identities, and modification times
across each check. Reads can affect access times. It removes the fixture,
manifest, and extracted runtime directory at exit.

For an actual release export, use the [exact-file manifest](../release-manifest/README.md)
to check the full export alongside these declared layout rules. Keep real
packages, manifests, rules, and diagnostic output private.
