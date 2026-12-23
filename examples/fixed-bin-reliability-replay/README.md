# Fixed-Bin Reliability Reporter replay

Compare predicted fault probabilities with declared outcome rates in fixed
bins. The replay reuses the four fictional HVAC cases from the
[Binary Probability Error Calculator replay](../binary-probability-error-replay/README.md).
It performs no model inference or calibration.

| Case | Expected CLI result |
| --- | --- |
| Valid bins | Exit 0 and `PASS`. Bench C's `0.5` prediction goes into the upper bin. The two bins have signed gaps of `-1/8` and `3/8`, for a weighted absolute gap of `1/4`. |
| Gap between bins | Exit 1 and `REVIEW_REQUIRED` with `BIN_DOMAIN_GAP`. The uncovered interval runs from `0.4` to `0.5`. The reporter retains the gap diagnostic and withholds the metrics and report hash. |
| Missing outcome | Exit 1 and `REVIEW_REQUIRED` with `OUTCOME_MISSING`. The bins remain valid. The reporter identifies bench D and withholds the metrics and report hash. |

Keep real predictions, outcomes, and reports private.

## Prepare the public reporter

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the reporter
and its MIT license and origins notice before going offline. The replay checks
their byte lengths and SHA-256 hashes against the pinned source.
[Pinned public reporter and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/reliability-bin-reporter)

```sh
reporter_dir="$(mktemp -d)"
reporter_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/reliability-bin-reporter'
for file in bins.py probability_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$reporter_dir/$file" "$reporter_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the `reporter_dir` from the download step. The fresh Linux network namespace
has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/fixed-bin-reliability-replay/replay.py \
  --reporter-dir "$reporter_dir"
```

Expect `"result": "PASS"` for the replay. It checks all three CLI reports,
compares input and scratch fingerprints after each case, and removes the
scratch directory. The downloaded public files remain in `reporter_dir`.
