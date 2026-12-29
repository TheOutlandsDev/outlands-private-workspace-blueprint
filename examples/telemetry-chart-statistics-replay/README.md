# Telemetry Chart Statistics replay

Summarize fictional telemetry with the public `series_stats`, `percentile`,
and `nice_axis_max` helpers. Standard JSON fixtures encode non-finite samples
as strings, which the replay converts before calling the helpers.

[![OUTLANDS Telemetry Chart Statistics showing five usable fictional readings and four excluded samples](../../assets/telemetry-chart-mixed-readings-branded.jpg)](../../assets/telemetry-chart-mixed-readings-branded.jpg)

*The fictional mixed series keeps zero as a usable reading. The median is 20,
p95 is 38, and the verified axis ceiling is 50.*

| Seeded case | Expected result |
| --- | --- |
| Mixed readings | From 0, 10, 20, 30, and 40 mixed with missing and non-finite values, the mean and median are both 20, p95 is 38, and the axis ceiling is 50. |
| No usable readings | Statistics and median are null, and the default axis ceiling is 1. |
| Axis headroom | With the default 8% headroom, a peak of 45 gets a ceiling of 50, and a peak of 49 gets a ceiling of 100. |

The replay consumes only its checked-in fictional series. Keep live
telemetry and databases private.

## Prepare the public chart helpers

Use Linux with Python 3.12, `curl`, and `unshare`. Download the
[pinned MIT charting files and license](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/telemetry-chart-statistics)
before going offline. The replay checks each file's length and SHA-256.

```sh
chart_dir="$(mktemp -d)"
mkdir "$chart_dir/sentinel_monitor"
chart_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/telemetry-chart-statistics'
for file in LICENSE sentinel_monitor/__init__.py sentinel_monitor/charting.py; do
  curl -q --fail --silent --show-error --location \
    --output "$chart_dir/$file" "$chart_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/telemetry-chart-statistics-replay/replay.py \
  --chart-dir "$chart_dir"
```

Expect `"result": "PASS"`. The replay checks the exact reports and fixture
fingerprints, then removes all staged inputs and copies. The downloaded chart
helpers stay in `chart_dir`.
