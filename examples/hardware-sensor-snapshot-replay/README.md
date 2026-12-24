# Hardware Sensor Snapshot Validator replay

Validate saved fictional temperature readings with a fixed reference time and
a 20-second maximum age. The fixture's administrator flag is a declaration in
the input. The validator reads the saved file without probing hardware.

| Seeded case | Expected CLI result |
| --- | --- |
| Fresh at the limit | Exit 0. At exactly 20 seconds old, the snapshot returns CPU temperatures of 42 and 48 Celsius and a GPU temperature of 55 Celsius. The fan row is omitted. |
| Stale snapshot | Exit 1 and zero readings. The same snapshot one second older reports `Unavailable: sensor snapshot is stale (21s)`. |
| Insufficient CPU readings | Exit 1 and zero readings. A fresh snapshot with one valid CPU and one valid GPU temperature reports fewer than two CPU temperature readings. |

Keep real hardware identifiers, sensor snapshots, and monitoring records private.

## Prepare the public validator

Use Linux with Python 3.12, `curl`, and `unshare`. Download the
[pinned MIT validator and license](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/hardware-sensor-snapshot-validator)
before going offline. The replay checks each file's length and SHA-256.

```sh
validator_dir="$(mktemp -d)"
mkdir "$validator_dir/sensor_snapshot"
validator_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/hardware-sensor-snapshot-validator'
for file in LICENSE sensor_snapshot/__init__.py sensor_snapshot/__main__.py sensor_snapshot/validator.py; do
  curl -q --fail --silent --show-error --location \
    --output "$validator_dir/$file" "$validator_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/hardware-sensor-snapshot-replay/replay.py \
  --validator-dir "$validator_dir"
```

Expect `"result": "PASS"`. The replay checks exact output, exit codes, fixture
hashes, and scratch cleanup. The downloaded validator stays in
`validator_dir`.
