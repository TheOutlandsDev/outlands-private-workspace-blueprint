# SQLite Telemetry Store replay

Write fictional snapshots and alerts through the public `SqliteStore` API.
Each case owns a separate disposable database.

| Seeded case | Expected result |
| --- | --- |
| Clean save | One sample and one critical alert survive a clean close. The database reports WAL mode and the session has a clean exit record. |
| Unclean session | Reopening under the same fictional boot time reports `previous_unclean` and a possible application interruption. The first session remains marked unclean. |
| Retention boundary | At the last sample timestamp, the sample and alert one second older than the 30-day cutoff are pruned. The rows exactly at the cutoff remain, along with the newest sample. |

The replay checks saved rows through SQLite after writing through the store.
It uses supplied timestamps for retention and reports the seeded session
results without including generated session IDs or wall-clock timestamps.
Keep actual telemetry databases, snapshots, and alerts private.

## Prepare the public store

Use Linux with Python 3.12, `curl`, and `unshare`. Download the
[pinned MIT source and license](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/sqlite-telemetry-store)
before going offline. The replay checks each file's length and SHA-256.

```sh
store_dir="$(mktemp -d)"
mkdir "$store_dir/sentinel_monitor"
store_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/sqlite-telemetry-store'
for file in LICENSE sentinel_monitor/__init__.py sentinel_monitor/models.py sentinel_monitor/storage.py; do
  curl -q --fail --silent --show-error --location \
    --output "$store_dir/$file" "$store_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/sqlite-telemetry-store-replay/replay.py \
  --store-dir "$store_dir"
```

Expect `"result": "PASS"`. The replay checks exact results and fixture
fingerprints and removes all three scratch databases and SQLite sidecar
files. The downloaded store stays in `store_dir`.
