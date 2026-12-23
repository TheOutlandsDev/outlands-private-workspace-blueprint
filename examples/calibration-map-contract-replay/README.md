# Calibration Map Contract Checker replay

Compare explicit probability maps for the fictional model and labels used in the
[Fixed-Bin Reliability Reporter replay](../fixed-bin-reliability-replay/README.md).
The maps use four declared points covering input probabilities from zero to one.

| Case | Expected CLI result |
| --- | --- |
| Equivalent maps | Exit 0 and `PASS`. The points are reordered and the midpoint is written as `0.50`. Normalization produces no change and both map hashes match. |
| Valid midpoint change | Exit 1 and `REVIEW_REQUIRED` with `MAP_CHANGE_REQUIRES_REVIEW`. Revision 2 changes only the midpoint output from `0.5` to `0.6`. Both qualified map hashes are returned. |
| Decreasing output | Exit 1 and `REVIEW_REQUIRED` with `MAP_NOT_MONOTONE`. The output falls from `0.6` to `0.4` as input rises from `0.5` to `0.75`. The comparison and both qualified map hashes are withheld. |

The replay compares declarations without fitting or applying a map. Keep real
predictions, fitted maps, and reports private.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the checker
and its MIT license and origins notice before going offline. The replay checks
their byte lengths and SHA-256 hashes against the pinned source.
[Pinned public checker and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/calibration-map-checker)

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/calibration-map-checker'
for file in maps.py probability_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the `checker_dir` from the download step. The fresh Linux network namespace
has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/calibration-map-contract-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` for the replay. It checks the complete CLI reports,
compares fixture and scratch fingerprints after each case, and removes the
scratch directory. The downloaded public files remain in `checker_dir`.
