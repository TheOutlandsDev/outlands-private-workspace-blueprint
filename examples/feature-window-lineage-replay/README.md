# Feature Window Lineage Checker replay

Check which revisions of fictional duct-pressure readings can contribute to
a feature window. The target is period 4. With cutoff 3, a one-period lag and
a two-point window, the feature uses periods 1 and 2. The cutoff is inclusive.

| Seeded case | Expected CLI result |
| --- | --- |
| Valid window | Exit 0 and `PASS`. The checker returns lineage for periods 1 and 2, including the corrected period-1 reading first available at cutoff 3. |
| Late reading | Exit 1 and `REVIEW_REQUIRED` with `CONTRIBUTOR_AVAILABLE_AFTER_ORIGIN`. The period-2 reading becomes available at period 4, so the checker withholds lineage. |
| Stale revision | Exit 1 and `REVIEW_REQUIRED` with `STALE_OBSERVATION_REVISION`. The original period-1 reading has a valid hash, but its correction was available at cutoff 3. The checker withholds lineage. |

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned public checker, MIT license, and origins notice](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/feature-window-lineage-checker)
before going offline. The replay checks every file's byte length and SHA-256
hash before it runs the checker.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/feature-window-lineage-checker'
for file in features.py temporal_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay commands. The fresh Linux
network namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/feature-window-lineage-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It compares the full CLI reports and
exit codes, checks the fixture and scratch fingerprints after each case, and
removes the scratch directory. The downloaded public checker files remain in
`checker_dir`. The example checks declared availability and lineage without
calculating feature values or training a model. Keep real telemetry and reports
private.
