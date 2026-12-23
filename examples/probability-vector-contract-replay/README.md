# Probability Vector Contract Checker replay

Check declared probabilities for the fictional HVAC classes fan fault,
filter fault, and normal. The checker tests class coverage and exact sums
before a vector is used for scoring or calibration.

| Case | Expected CLI result |
| --- | --- |
| Complete vector | Exit 0 and `PASS`. The values `0.5`, `0.50`, and `0` sum to exactly one. Zero is present, and the checker returns the vector and qualified-case hashes. |
| Sum below one | Exit 1 and `REVIEW_REQUIRED` with `PROBABILITY_SUM_NOT_ONE`. The three `0.333333` values sum to exactly `999999/1000000`. The vector and qualified-case hashes are withheld. |
| Missing class values | Exit 1 and `REVIEW_REQUIRED` with `PROBABILITIES_MISSING`. The fan-fault entry is omitted and filter-fault is explicitly null. The normal value remains zero. The checker lists both missing classes and withholds the sum, vector hash, and qualified-case hash. |

The replay checks declarations without running inference or renormalizing any
probabilities. Keep real predictions, class labels, and reports private.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the checker
and its MIT license and origins notice before going offline. The replay checks
their byte lengths and SHA-256 hashes against the pinned source.
[Pinned public checker and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/probability-vector-checker)

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/probability-vector-checker'
for file in vectors.py probability_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the `checker_dir` from the download step. The fresh Linux network namespace
has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/probability-vector-contract-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` for the replay. It checks the complete CLI reports,
compares fixture and scratch fingerprints after each case, and removes the
scratch directory. The downloaded public files remain in `checker_dir`.
