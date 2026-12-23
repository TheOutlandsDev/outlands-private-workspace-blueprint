# Test Run Coverage Checker replay

Reconcile a fictional duct-pressure test run against two planned cases. The
normal-reading case expects exit 0 and the out-of-range case expects exit 2.
Each match requires the expected exit code, stdout hash, and stderr hash.

| Seeded case | Expected CLI result |
| --- | --- |
| Complete run | Exit 0 and `PASS`. Both results are complete and match their expectations, including the expected exit 2. Counts are 2 planned, 2 completed, and 2 matched. |
| Missing result | Exit 1 and `REVIEW_REQUIRED` with `RESULT_MISSING`. The out-of-range case has no result. Counts are 2 planned, 1 completed, and 1 matched. |
| Incomplete output | Exit 1 and `REVIEW_REQUIRED` with `OUTPUT_INCOMPLETE`. The out-of-range case reports completion, but its output capture is incomplete. Counts are 2 planned, 2 completed, and 1 matched. |

Both review cases retain the per-case assessment and run hashes. The affected
case has a null match value, and the checker withholds the qualified scope hash.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned public checker, MIT license, and origins notice](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/test-run-coverage-checker)
before going offline. The replay verifies each file's byte length and SHA-256
hash before it runs the checker.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/test-run-coverage-checker'
for file in runs.py test_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay commands. The fresh Linux
network namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/test-run-coverage-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It compares the complete CLI
reports and exit codes, checks the fixture and scratch fingerprints after each
case, and removes the scratch directory. The downloaded public files remain
in `checker_dir`. The checker reconciles fictional declarations without
executing the declared tests. Keep real cases and results private.
