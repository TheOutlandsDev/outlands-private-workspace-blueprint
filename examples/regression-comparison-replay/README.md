# Regression Comparison Reporter replay

Compare baseline and candidate results for a fictional duct-pressure check.
Each run binds its declared result to an exact case revision and expectation.
The fixtures contain digests derived from invented strings.

| Seeded case | Expected CLI result |
| --- | --- |
| Same contract and output | Exit 0 and `PASS`. Both runs match the expectation under the same case revision. The reporter classifies the case as `unchanged_match` and returns a qualified scope hash. |
| Same contract, different output | Exit 1 and `REVIEW_REQUIRED` with `REGRESSION`. The baseline matches, but the candidate declares a different stdout hash. The qualified scope hash is withheld. |
| Changed case contract | Exit 1 and `REVIEW_REQUIRED` with `INCOMPARABLE_CONTRACT`. Both runs match their own expectations and declare the same output hash, but the candidate uses a newer case revision with a different definition hash. The qualified scope hash is withheld. |

## Prepare the public reporter

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned public reporter, MIT license, and origins notice](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/regression-comparison-reporter)
before going offline. The replay verifies each file's byte length and SHA-256
hash before it runs the reporter.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/regression-comparison-reporter'
for file in regressions.py test_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay commands. The fresh Linux
network namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/regression-comparison-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It compares the complete CLI
reports and exit codes, checks the fixture and scratch fingerprints after each
case, and removes the scratch directory. The downloaded public files remain
in `checker_dir`. The reporter checks the declared comparison and leaves actual
test execution and release approval unverified. Keep real test inputs, outputs,
and release records private.
