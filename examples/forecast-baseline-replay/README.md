# Offline Forecast Baseline Evaluator replay

Score one-step baselines on fictional duct-pressure readings. The first two
readings provide the initial history. Each of the next four readings is scored
against a prediction using only earlier readings. MAE is mean absolute error.
RMSE is root mean squared error.

[![OUTLANDS Forecast Baseline Evaluator comparing three baselines on four fictional holdouts](../../assets/forecast-baseline-comparison-branded.jpg)](../../assets/forecast-baseline-comparison-branded.jpg)

*MAE and RMSE are both 4 for last value, 2 for the two-reading mean, and 0
for the two-period seasonal baseline. The missing and conflicting inputs
produce no scores.*

| Seeded case | Expected result |
| --- | --- |
| Alternating series | Exit 0 and `PASS`. Across four holdouts, last-value scores MAE and RMSE of 4, a two-reading mean scores 2, and a two-period seasonal-naive baseline scores 0. |
| Missing period | Exit 1 and `REVIEW_REQUIRED` with `FORECAST_ORDER_OR_GAP`. Period 2 is missing and no scores are emitted. |
| Conflicting reading | Exit 1 and `REVIEW_REQUIRED` with `BATCH_REVIEW_REQUIRED`. Two values for period 2 produce `RECORD_CONFLICT` during ingestion and no scores are emitted. |

## Prepare the public evaluator

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned public evaluator, ingestion core, MIT license, and format notes](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/forecast-baseline-evaluator)
before going offline. The replay verifies each file's byte length and SHA-256
hash before it uses the library.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/forecast-baseline-evaluator'
for file in evaluator.py ingestion.py LICENSE FORMAT.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay commands. The fresh Linux
network namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/forecast-baseline-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It passes each fixed fixture to a
small adapter that calls the public `ingest_jsonl` and `rolling_score` APIs.
The replay compares the complete reports and exit codes, checks the fixture
and scratch fingerprints after each case, and removes its scratch directory.
The downloaded public files remain in `checker_dir`. The scores describe the
invented pattern. Keep real telemetry and forecast results private.
