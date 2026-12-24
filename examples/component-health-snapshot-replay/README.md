# Component Health Snapshot Checker replay

Check a fictional component's declared health observation at cutoff 100. The
fixture policy allows observations up to 60 ticks old and binds each
observation to an exact component revision.

| Seeded case | Expected CLI result |
| --- | --- |
| Fresh at the limit | Exit 0 and `PASS`. The healthy observation at tick 40 is exactly 60 ticks old. The checker returns a qualified scope hash. |
| Future observation | Exit 1 and `REVIEW_REQUIRED` with `OBSERVATION_FUTURE`. The observation at tick 101 has no calculated age and the checker withholds the qualified scope hash. |
| Fresh maintenance state | Exit 1 and `REVIEW_REQUIRED` with `DECLARED_STATE_NOT_HEALTHY`. The observation remains fresh, the report preserves `maintenance`, and the checker withholds the qualified scope hash. |

The checker evaluates the supplied declarations. The replay verifies that
`actual_health_verified` is false in every report. Keep actual component
snapshots and health observations private.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned MIT checker source and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/component-health-snapshot-checker)
before going offline. The replay checks each file's byte length and SHA-256.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/component-health-snapshot-checker'
for file in health.py health_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/component-health-snapshot-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the three-case replay. It checks each complete
report and exit code, confirms the fixture and scratch fingerprints after each
case, and removes scratch on exit. The downloaded checker stays in
`checker_dir`.
