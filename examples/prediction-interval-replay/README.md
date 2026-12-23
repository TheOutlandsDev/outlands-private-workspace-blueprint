# Prediction Interval Coverage Checker replay

Match fictional duct-pressure intervals to observations at one-period and
three-period horizons. The fixtures declare nominal coverage of 80%. Both
endpoints count as covered, and mean outside distance includes zero for each
covered outcome.

| Seeded case | Expected CLI result |
| --- | --- |
| Inclusive endpoints | Exit 0 and `PASS`. Observations of 10 and 14 both fall in [10, 14]. Both outcomes are covered, mean width is 4, and mean outside distance is 0. |
| Misses on both sides | Exit 0 and `PASS`. Observations of 8 and 17 yield one below and one above, zero covered outcomes, and mean outside distance of 5/2. The one-period and three-period groups report outside distances of 2 and 3, respectively. |
| Reversed bounds | Exit 1 and `REVIEW_REQUIRED`. The interval [14, 10] produces `INTERVAL_ORDER_INVALID` and leaves its observation with `UNUSED_OUTCOME`. Overall and per-horizon metrics are withheld. |

A passing report describes a complete cohort. Even zero observed coverage can
produce a passing report when both misses are fully accounted for.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned public checker, MIT license, and origins notice](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/prediction-interval-checker)
before going offline. The replay verifies each file's byte length and SHA-256
hash before it runs the checker.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/prediction-interval-checker'
for file in intervals.py metrics_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay commands. The fresh Linux
network namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/prediction-interval-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It compares the complete CLI
reports and exit codes, checks the fixture and scratch fingerprints after each
case, and removes the scratch directory. The downloaded public files remain in
`checker_dir`. The checker describes coverage of the supplied intervals and
leaves calibration unverified. Keep real forecasts, intervals, and readings
private.
