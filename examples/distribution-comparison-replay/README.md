# Distribution Comparison Reporter replay

Compare two batches of fictional duct-pressure readings using the same fixed
bins, [0, 10) and [10, 20]. The first bin excludes 10 and the final bin includes
20. The report also counts readings below the range, above the range, or missing.

| Seeded case | Expected CLI result |
| --- | --- |
| Matching distributions | Exit 0 and `PASS`. Each batch contains 0, 5, 10, and 20. Both bins contain two readings on each side, and total variation distance is 0. |
| Changed distribution | Exit 0 and `PASS`. Current readings 5, −1, 21, and null produce one reading in the first bin and one each in the below-range, above-range, and missing buckets. The second bin has zero current readings. Total variation distance is 3/4. |
| Conflicting reading | Exit 1 and `REVIEW_REQUIRED`. Two values share a current reading ID. Both rows report `IDENTITY_CONFLICT`, and the comparison is withheld. |

Total variation distance is half the sum of the absolute differences in bucket
shares. A passing report describes the supplied batches and declared bins.
Inference about drift remains outside the report.

## Prepare the public reporter

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned public reporter, MIT license, and origins notice](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/distribution-comparison-reporter)
before going offline. The replay verifies each file's byte length and SHA-256
hash before it runs the reporter.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/distribution-comparison-reporter'
for file in distributions.py metrics_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay commands. The fresh Linux
network namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/distribution-comparison-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It compares the complete CLI
reports and exit codes, checks the fixture and scratch fingerprints after each
case, and removes the scratch directory. The downloaded public files remain
in `checker_dir`. Keep real readings and bin policies private.
