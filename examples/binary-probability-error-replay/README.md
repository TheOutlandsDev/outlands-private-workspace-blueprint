# Binary Probability Error Calculator replay

Compare four fictional HVAC fault probabilities with declared outcomes. The
calculator treats `fault` as 1 and `normal` as 0, squares the difference
between each probability and outcome, and averages across the complete cohort.

| Case | Expected CLI result |
| --- | --- |
| Complete evidence | Exit 0 and `PASS`. The per-case errors are `1/16`, `1/16`, `1/4`, and `0/1`. The total is `3/8` and the mean is `3/32`. |
| Incomplete outcomes | Exit 1 and `REVIEW_REQUIRED` with `OUTCOME_MISSING` for bench D and `OUTCOME_UNKNOWN` for bench C. The report retains both available per-case errors and withholds the aggregate score and evaluation hash. |
| Stale prediction | Exit 1 and `REVIEW_REQUIRED` with `CASE_SNAPSHOT_MISMATCH`. Bench A's prediction still refers to revision 1 after the case and outcome reference advance to revision 2. The assessment, score, and evaluation hash are withheld. |

The replay uses supplied probabilities and outcomes. It performs no inference
or model fitting. Keep real predictions, outcomes, and reports private.

## Prepare the public calculator

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the calculator
and its MIT license and origins notice before going offline. The replay checks
their byte lengths and SHA-256 hashes against the pinned source.
[Pinned public calculator and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/binary-probability-error-calculator)

```sh
calculator_dir="$(mktemp -d)"
calculator_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/binary-probability-error-calculator'
for file in errors.py probability_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$calculator_dir/$file" "$calculator_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the `calculator_dir` from the download step. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/binary-probability-error-replay/replay.py \
  --calculator-dir "$calculator_dir"
```

Expect `"result": "PASS"` for the replay. It checks the complete CLI reports,
compares fixture and scratch fingerprints after each case, and removes the
scratch directory. The public files remain in `calculator_dir` for reuse.
