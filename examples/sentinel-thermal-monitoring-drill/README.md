# Sentinel thermal monitoring drill

Validate fictional CPU readings, evaluate thermal alerts, and check what
survives in SQLite. The drill uses a fixed UTC clock, a 20-second freshness
limit, and the pinned evaluator's defaults of 85 °C for critical CPU temperature
and three consecutive samples for alerting. Each case gets its own evaluator
and temporary database.

| Seeded case | Expected result |
| --- | --- |
| Normal | A snapshot exactly 20 seconds old is accepted. One sample and its two CPU readings persist, with zero alerts. |
| Overheating and recovery | Three fresh package readings of 86, 87, and 88 °C produce one critical alert on the third tick. A fourth reading of 46 °C clears the active alert. Four samples, eight sensor readings, and the original alert remain after reopening SQLite. |
| Stale | A 21-second-old snapshot with a high package temperature is rejected before evaluation. Zero samples, sensor readings, or alerts persist. |

The fixtures provide clock offsets, snapshot ages, and package temperatures.
The drill builds two fictional CPU readings per snapshot, maps validated readings
to the public telemetry model, and checks the evaluator and persisted rows
separately. It loads only the validator, evaluator and store and has no
notification sender or live hardware collector.

## Prepare the public dependencies

Use Linux with Python 3.12, `curl`, and `unshare`. Fetch the MIT-licensed
[validator][validator], [alert evaluator][evaluator], and [SQLite store][store]
from the same public tools commit. The replay verifies the sizes and SHA-256
hashes before importing any of their code.

```sh
runtime_dir="$(mktemp -d)"
mkdir "$runtime_dir/sensor_snapshot" "$runtime_dir/sentinel_monitor"
source_url='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools'

fetch() {
  curl -q --fail --silent --show-error --location \
    --output "$runtime_dir/$2" "$source_url/$1/$2"
}

for file in LICENSE sensor_snapshot/__init__.py sensor_snapshot/validator.py; do
  fetch hardware-sensor-snapshot-validator "$file" || exit 1
done
for file in __init__.py alerts.py config.py models.py; do
  fetch telemetry-alert-evaluator "sentinel_monitor/$file" || exit 1
done
fetch sqlite-telemetry-store sentinel_monitor/storage.py || exit 1
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/sentinel-thermal-monitoring-drill/replay.py \
  --runtime-dir "$runtime_dir"
```

Expect `"result": "PASS"`, with `fixtures_unchanged` and `scratch_removed`
both `true`. The prepared public dependencies stay in `runtime_dir`. Keep
actual hardware identifiers, snapshots, and monitoring databases private.

[validator]: https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/hardware-sensor-snapshot-validator
[evaluator]: https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/telemetry-alert-evaluator
[store]: https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/sqlite-telemetry-store
