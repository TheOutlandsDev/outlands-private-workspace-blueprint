# Forecast Error Analyzer replay

Match fictional duct-pressure forecasts with observations by series and target
period. Error is the predicted value minus the observed value. The fixture
covers one-period and three-period horizons.

| Seeded case | Expected CLI result |
| --- | --- |
| Complete cohort | Exit 0 and `PASS`. Three matched errors of +2, −2, and +1 yield mean error 1/3, MAE 5/3, MSE 3, and RMSE approximately 1.732050807569. An exact duplicate forecast adds no weight. |
| Pending outcome | Exit 1 and `REVIEW_REQUIRED` with `PENDING_OUTCOME`. Two matches are resolved. Overall and per-horizon scores are withheld. |
| Conflicting outcomes | Exit 1 and `REVIEW_REQUIRED`. Two values for period 6 cause `IDENTITY_CONFLICT` and leave the period-6 forecast with `MISSING_OUTCOME`. Overall and per-horizon scores are withheld. |

For the complete cohort, the one-period group has mean error 0, MAE 2, and
MSE 4. The three-period group has one error of +1. MAE is mean absolute error,
MSE is mean squared error, and RMSE is its square root.

## Prepare the public analyzer

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned public analyzer, MIT license, and origins notice](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/forecast-error-analyzer)
before going offline. The replay verifies each file's byte length and SHA-256
hash before it runs the analyzer.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/forecast-error-analyzer'
for file in forecast_errors.py metrics_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay commands. The fresh Linux
network namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/forecast-error-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It compares the complete CLI
reports and exit codes, checks the fixture and scratch fingerprints after
each case, and removes the scratch directory. The downloaded public files
remain in `checker_dir`. The analyzer uses declared forecasts and observations
without training a model or generating predictions. Keep real data and scores
private.
