# XML Recipe Inspector replay

Run the published inspector against three generated Paper Finch fixtures.
Each accepted recipe describes two invented lines and one measurement.

| Case | Expected CLI result |
| --- | --- |
| Known geometry | One module, one measurement and one overlay row. The midpoint offset is 3 and 4 pixels, or 0.75 and 1.0 micrometers at the fictional calibration. JSON and CSV agree. |
| Missing geometry | The module has no Y origin, so `origin_y` is JSON `null`. The measurement and overlay row stay the same. |
| Invalid calibration | A nonfinite required pixel size returns `NONFINITE_NUMBER` with exit 2 before creating a report directory. |

## Prepare the public release

Use Linux, Python 3.12 through 3.15, `unshare`, and `ip`. Download
`xml-recipe-inspector-0.1.0.zip` before going offline. The replay verifies
the published SHA-256 and extracts the two runtime scripts and the license
inside scratch. [XML Recipe Inspector 0.1.0](https://github.com/TheOutlandsDev/outlands-public-tools/releases/tag/xml-recipe-inspector-v0.1.0)

## Run offline from the Blueprint root

Set `recipe_zip` to the downloaded archive and `recipe_python` to the
selected Python executable.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec "$1" -I -B examples/xml-recipe-replay/replay.py --inspector-zip "$2"
' sh "$recipe_python" "$recipe_zip"
```

Expect `result: PASS`, including the expected rejection. The replay checks
the input and runtime file paths, bytes, modes, inode identities, and
modification times after each case. Reads can affect access times. It removes
all generated XML, reports, and runtime copies before reporting success.

The midpoint offsets are checks on invented coordinates. No image files or
vendor application are needed. Keep real recipes, identifiers, calibration
values, and generated reports out of the replay.
