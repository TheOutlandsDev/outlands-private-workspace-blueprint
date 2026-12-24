# Telemetry Alert Evaluator replay

Evaluate fictional CPU snapshots with the public `AlertEngine` and its
default three-sample sustain rule and 15-minute repeat interval. Each
case starts with a fresh evaluator and uses fixed sample timestamps.

| Seeded case | Expected result |
| --- | --- |
| Sustained spike | At seconds 0, 1, and 2, CPU is 96%. Active severity is `normal`, `normal`, then `critical`. The emitted alert counts are 0, 0, and 1. |
| Repeat boundary | After the first critical alert at second 2, CPU stays at 96%. No new alert is returned at second 901. One critical alert is returned at second 902, exactly 15 minutes after the first. |
| Recovery | After the first critical alert, CPU returns to 10% at second 3. Active severity becomes `normal`, the active alert clears, and the evaluator returns no new alert. |

The replay inspects the in-memory alert events returned by the evaluator.
It loads no notification sender or live collector. Keep real telemetry and
notification settings private.

## Prepare the public evaluator

Use Linux with Python 3.12, `curl`, and `unshare`. Download the
[pinned MIT source and license](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/telemetry-alert-evaluator)
before going offline. The replay verifies each downloaded file's length
and SHA-256 hash.

```sh
evaluator_dir="$(mktemp -d)"
mkdir "$evaluator_dir/sentinel_monitor"
evaluator_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/telemetry-alert-evaluator'
for file in LICENSE sentinel_monitor/__init__.py sentinel_monitor/alerts.py sentinel_monitor/config.py sentinel_monitor/models.py; do
  curl -q --fail --silent --show-error --location \
    --output "$evaluator_dir/$file" "$evaluator_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/telemetry-alert-evaluator-replay/replay.py \
  --evaluator-dir "$evaluator_dir"
```

Expect `"result": "PASS"`. The replay checks emitted alert counts, active
severity, and active alert keys at every sample. It checks fixture and
scratch fingerprints after each case and removes its scratch directory.
The downloaded evaluator stays in `evaluator_dir`.
